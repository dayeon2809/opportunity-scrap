from collections import Counter
import argparse
import importlib
import json
import os
import tempfile
from time import monotonic, thread_time
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import OPENAI_API_KEY, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL
from core.dedupe import dedupe_run
from core.global_pipeline import run_global
from core.global_store import finish_source, init_global, source_states
from core.normalize import normalize_opportunity
from core.sqlite_store import refresh_domestic_candidates, save_rows
from core.supabase_sync import sync_rows
from core.validate import domestic_status, validate_opportunity
from crawlers.global_sources import registry

DOMESTIC_SOURCES = (
    {"id": "artnuri", "name": "아트누리", "url": "https://www.artnuri.or.kr/crawler/info/search.do?key=2301170002"},
    {"id": "artmore", "name": "아트모아", "url": "https://artmore.kr/sub/recruit/search_list.do"},
)
SOURCES = tuple(source["id"] for source in DOMESTIC_SOURCES)


def run_source(source, args):
    module = importlib.import_module(f"crawlers.{source}")
    raw_rows = module.fetch_opportunities(max_pages=args.max_pages, max_items=args.limit, delay=args.delay)
    normalized, raw_by_key, errors_by_key = [], {}, {}
    counts = Counter()
    inactive = []
    now = datetime.now(timezone.utc)
    for raw in raw_rows:
        row = normalize_opportunity(raw)
        key = (row["source"], row["external_id"])
        if key not in raw_by_key:
            raw_by_key[key] = raw
            state = domestic_status(row, now)
            row["raw_data"] = {**row["raw_data"], "application_status": state}
            errors_by_key[key] = validate_opportunity(row)
            if state not in {"open", "rolling"}:
                errors_by_key[key].append("application:" + state)
                inactive.append(row)
            counts[state] += 1
        normalized.append(row)
    normalized = dedupe_run(normalized)
    save_rows(normalized, raw_by_key, errors_by_key)
    valid = [row for row in normalized if not errors_by_key[(row["source"], row["external_id"])]]
    return {
        "source": source, "fetched": len(raw_rows), "normalized": len(normalized), "valid": len(valid),
        "active": len(valid), "closed": counts["closed"], "cancelled": counts["cancelled"],
        "held_for_review": len(normalized) - len(valid) - counts["closed"] - counts["cancelled"],
        "validation_errors": [
            {"external_id": row["external_id"], "reasons": errors_by_key[(row["source"], row["external_id"])]}
            for row in normalized if errors_by_key[(row["source"], row["external_id"])]
        ],
        "supabase": sync_rows(valid, dry_run=not args.apply, inactive=inactive, insert_only=args.insert_only),
    }


def save_report(report, payload, destination):
    if destination is None:
        if "global" not in report:
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        destination = ROOT / "reports" / f"global-run-{stamp}.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                     prefix=".run-", delete=False) as report_file:
        temporary = Path(report_file.name)
        try:
            report_file.write(payload + "\n")
            report_file.flush()
            os.fsync(report_file.fileno())
        except BaseException:
            report_file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def main():
    entries = registry()
    parser = argparse.ArgumentParser(description="Collect domestic and international arts opportunities.")
    parser.add_argument("--source", choices=("all", "domestic", "global", *SOURCES, *entries), default="all")
    parser.add_argument("--country", type=str.upper, help="Filter sources by two-letter country code.")
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--limit", type=int, default=20, help="Maximum details per source.")
    parser.add_argument("--delay", type=float, default=0.8)
    parser.add_argument("--workers", type=int, default=4, help="Concurrent independent global sources.")
    parser.add_argument("--apply", action="store_true", help="Write validated domestic rows to the legacy POPOK table.")
    parser.add_argument("--sync-verified-inventory", action="store_true",
                        help="Append verified global opportunities to the existing Office PostgreSQL inventory.")
    parser.add_argument("--insert-only", action="store_true", help="Preserve all existing domestic records and insert only new review drafts.")
    parser.add_argument("--dry-run", action="store_true", help="Use SQLite and report planned database changes (default).")
    parser.add_argument("--status-only", action="store_true", help="Recompute known global statuses without scraping.")
    parser.add_argument("--retry-failed", action="store_true", help="Only rerun sources that previously failed.")
    parser.add_argument("--enrich", action="store_true", help="Translate and extract facts with the configured OpenAI key.")
    parser.add_argument("--enrichment-limit", type=int, default=50, help="Cap new OpenAI requests for this run.")
    parser.add_argument("--list-sources", action="store_true", help="Print the registry and recent source health.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (not 1 <= args.max_pages <= 20 or not 1 <= args.limit <= 200 or not 0.2 <= args.delay <= 60
            or not 1 <= args.workers <= 8 or not 0 <= args.enrichment_limit <= 1000):
        parser.error("Invalid page, item, worker, delay or enrichment limit.")
    if args.sync_verified_inventory and (not args.apply or args.source != "all" or not args.insert_only):
        parser.error("--sync-verified-inventory requires --source all --apply --insert-only")
    if args.apply and args.dry_run:
        parser.error("--apply and --dry-run are mutually exclusive.")
    if args.apply and not (
        args.source in ("all", "domestic", *SOURCES) and args.country in (None, "KR") and not args.status_only
    ):
        parser.error("The POPOK opportunities table only accepts legacy sources. Use export_global.py for the global staging plan.")
    if args.apply and not (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY):
        parser.error("--apply requires Supabase credentials.")
    if args.enrich and not OPENAI_API_KEY:
        parser.error("--enrich requires OPENAI_API_KEY.")
    if args.country and (len(args.country) != 2 or not args.country.isascii() or not args.country.isalpha()):
        parser.error("--country must be a two-letter country code.")
    init_global()
    health = source_states()
    if args.list_sources:
        domestic_registry = [
            {**entry, "country": "KR", "region": "Asia", "method": "html_list",
             "enabled": True, "verification": "collected", "priority": 1, "genres": []}
            for entry in DOMESTIC_SOURCES
        ]
        listing = [
            {**entry, "health": health.get(entry["id"])}
            for entry in [*domestic_registry, *entries.values()]
            if not args.country or entry["country"] == args.country
        ]
        print(json.dumps(listing, ensure_ascii=False, indent=2))
        return
    if args.source in entries and not entries[args.source]["enabled"]:
        parser.error("The selected source is disabled. See --list-sources for its verification state.")

    domestic = args.source in ("all", "domestic", *SOURCES) and args.country in (None, "KR")
    sources = (args.source,) if args.source in SOURCES else SOURCES
    reports = []
    if domestic and not args.status_only:
        for source in sources:
            if args.retry_failed and not health.get(source, {}).get("consecutive_failures"):
                continue
            start, cpu = monotonic(), thread_time()
            try:
                report = run_source(source, args)
                outcome = "collected" if report["fetched"] else "failed"
                finish_source(source, outcome, report["fetched"], "no domestic rows matched" if outcome == "failed" else None)
                if outcome == "failed":
                    report["error"] = "no domestic rows matched"
            except Exception as error:
                problem = f"{type(error).__name__}: {error}"
                finish_source(source, "failed", error=problem)
                report = {"source": source, "error": problem}
            report.update(fetch_ms=round((monotonic() - start) * 1000),
                          thread_cpu_ms=round((thread_time() - cpu) * 1000))
            reports.append(report)

    selected = sorted(
        (entry for key, entry in entries.items() if entry["enabled"] and args.source in ("all", "global", key)
         and (not args.country or args.country == entry["country"])
         and (not args.retry_failed or health.get(key, {}).get("consecutive_failures"))),
        key=lambda entry: (entry["priority"], entry["id"]),
    )
    report = {"mode": "apply" if args.apply else "dry-run", "reports": reports}
    if domestic:
        report["refreshed_domestic"] = refresh_domestic_candidates(sources, datetime.now(timezone.utc))
    if args.source in ("all", "global", *entries):
        report["global"] = run_global(selected, entries, args)
    if args.sync_verified_inventory:
        from core.weekly_inventory import sync_weekly_inventory
        report["office_inventory"] = sync_weekly_inventory(report["global"]["sources"], entries)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    save_report(report, payload, args.output)
    print(payload)
    global_result = report.get("global", {})
    if (any("error" in item or item.get("supabase", {}).get("conflicts") for item in reports)
            or any(item["outcome"] in {"failed", "partial"} for item in global_result.get("sources", []))
            or global_result.get("supabase", {}).get("error") or global_result.get("supabase", {}).get("conflicts")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
