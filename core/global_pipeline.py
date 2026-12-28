from collections import Counter
from functools import partial
from time import monotonic, thread_time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256

from core.config import OPPORTUNITY_FACTS_ONLY
from core.global_dedupe import edition_key, representatives
from core.global_enrich import EnrichmentError, OpenAIEnricher, input_hash
from core.global_opportunity import ACTIVE, normalize_global, refresh_status
from core.global_store import finish_source, get_enrichment, save_enrichment, stored_global, save_refreshed_rows
from core.sqlite_store import save_rows
from crawlers.global_sources import crawl
from crawlers.public_http import PublicHTTP, site


def _crawl(entry, args, blocked_sites=()):
    http = PublicHTTP(max(args.delay, entry.get("delay", 1)), blocked_sites=blocked_sites)
    try:
        return entry, crawl(entry, http, args.max_pages, args.limit), None
    except Exception as error:
        return entry, None, f"{type(error).__name__}: {error}"
    finally:
        http.close()


def timed_fetch(fetch, *args, **kwargs):
    # Measure in the worker. Results are consumed in registry order, which
    # can be much later than the end of a request.
    start, cpu = monotonic(), thread_time()
    result = fetch(*args, **kwargs)
    return result, {"fetch_ms": round((monotonic() - start) * 1000),
                    "thread_cpu_ms": round((thread_time() - cpu) * 1000)}


def _source_report(entry, result, error, enricher, counters, enrichment_limit):
    key = entry["id"]
    if error:
        finish_source(key, "failed", error=error)
        return {"source": key, "outcome": "failed", "error": error}

    errors = list(result.errors)
    records, raw_by_key = {}, {}
    for raw in result.records:
        try:
            content_hash = input_hash(raw)
            enrichment = get_enrichment(content_hash)
            if enrichment is not None:
                counters["cached"] += 1
            elif enricher and counters["requests"] < enrichment_limit:
                counters["requests"] += 1
                try:
                    enrichment = enricher(raw)
                    save_enrichment(content_hash, enrichment)
                except EnrichmentError as problem:
                    errors.append({"url": raw["source_url"], "stage": "enrichment", "reason": str(problem)})
                    counters["failed"] += 1
            row = normalize_global(raw, entry, enrichment=enrichment)
            years, editions = edition_key(raw["title"])
            if years or editions:
                episode = f'{raw["external_id"]}:{",".join(years)}:{",".join(editions)}'
                row["external_id"] = sha256(episode.encode()).hexdigest()[:32]
            row_key = (row["source"], row["external_id"])
            records[row_key] = row
            raw_by_key[row_key] = (
                {k: v for k, v in raw.items() if k not in {"text", "eligibility_text"}}
                if OPPORTUNITY_FACTS_ONLY or not raw["official_url"] else raw
            )
        except (KeyError, TypeError, ValueError) as problem:
            errors.append({"url": raw["source_url"], "stage": "normalize", "reason": str(problem)})
    errors_by_key = {
        key: ["application:" + row["global_details"]["status"]]
        for key, row in records.items() if row["global_details"]["status"] not in ACTIVE
    }
    save_rows(list(records.values()), raw_by_key, errors_by_key)
    failed_records = any(item["stage"] in {"detail", "normalize"} for item in errors)
    if records:
        outcome = "partial" if failed_records else "collected"
    else:
        outcome = "empty" if result.empty_confirmed else "failed"
    problem = next((item["reason"] for item in errors if item["stage"] in {"detail", "normalize"}), None)
    if outcome == "failed" and not problem:
        problem = "no opportunity details were collected"
    finish_source(key, outcome, len(records), problem or (errors[0]["reason"] if errors else None))
    report = {"source": key, "outcome": outcome, "discovered": result.discovered, "fetched": len(records), "issues": errors}
    if outcome == "failed":
        report["error"] = problem
    return report


def _summary(rows):
    all_statuses = Counter(row["global_details"]["status"] for row in rows)
    active = [row for row in rows if row["global_details"]["status"] in ACTIVE]
    active.sort(key=lambda row: (
        row["global_details"]["priority"],
        row["global_details"]["schedule"]["deadline_date"] or "9999",
        row["global_details"]["eligibility"]["korea_status"] not in {"eligible", "conditional"},
        not row["global_details"]["official_verified"],
    ))
    details = [row["global_details"] for row in active]
    official = [item for item in details if item["official_verified"]]
    return {
        "unique": len(rows), "active": len(active), "statuses": dict(all_statuses),
        "active_types": dict(Counter(item["opportunity_type"] for item in details)),
        "korea_eligible": sum(item["eligibility"]["korea_status"] == "eligible" for item in details),
        "korea_conditional": sum(item["eligibility"]["korea_status"] == "conditional" for item in details),
        "work_applications": sum("work" in (item["eligibility"]["applicant_types"] or []) for item in details),
        "airfare": sum(item["funding"]["airfare"] is True for item in details),
        "accommodation": sum(item["funding"]["accommodation"] is True for item in details),
        "both_airfare_and_accommodation": sum(item["funding"]["airfare"] is True and item["funding"]["accommodation"] is True for item in details),
        "official_verified": sum(item["official_verified"] for item in details),
        "application_verified": sum(item["application_verified"] for item in details),
        "korean_summary": sum(bool(item["summary_ko"]) for item in details),
        "verified_active": {
            "count": len(official),
            "types": dict(Counter(item["opportunity_type"] for item in official)),
            "korea_eligible": sum(item["eligibility"]["korea_status"] == "eligible" for item in official),
            "korea_conditional": sum(item["eligibility"]["korea_status"] == "conditional" for item in official),
            "work_applications": sum("work" in (item["eligibility"]["applicant_types"] or []) for item in official),
            "airfare": sum(item["funding"]["airfare"] is True for item in official),
            "accommodation": sum(item["funding"]["accommodation"] is True for item in official),
            "both_airfare_and_accommodation": sum(item["funding"]["airfare"] is True and item["funding"]["accommodation"] is True for item in official),
            "application_verified": sum(item["application_verified"] for item in official),
        },
        "samples": [
            {"title": item["title_ko"] or item["title_original"], "official_url": item["official_url"],
             "application_url": item["application_url"] if item["application_verified"] else None,
             "deadline_date": item["schedule"]["deadline_date"], "status": item["status"],
             "type": item["opportunity_type"], "korea_status": item["eligibility"]["korea_status"]}
            for item in details if item["official_verified"]
        ][:10],
    }


def run_global(selected, entries, args):
    counters = Counter()
    enricher = OpenAIEnricher() if args.enrich and selected else None
    reports = []
    if selected and not args.status_only:
        blocked_sites = {site(entry["url"]) for entry in entries.values() if entry["verification"] == "policy_restricted"}
        with ThreadPoolExecutor(max_workers=min(args.workers, len(selected))) as executor:
            for (entry, result, error), timing in executor.map(partial(timed_fetch, _crawl, args=args, blocked_sites=blocked_sites), selected):
                reports.append({**_source_report(entry, result, error, enricher, counters, args.enrichment_limit), **timing})

    rows = stored_global(tuple(key for key, entry in entries.items() if entry["enabled"]))
    changed = [row for row in rows if refresh_status(row)]
    save_refreshed_rows(changed)
    # Compare against all locally known sources even during a filtered run.
    merged = representatives(rows)
    selected_ids = {entry["id"] for entry in selected}
    scoped = [
        row for row in merged if any(
            link["id"] in selected_ids for link in row["global_details"]["sources"]
        )
    ]
    # Publishable opportunities require an identified, reachable organizer page.
    valid = [
        row for row in scoped
        if row["global_details"]["official_verified"] and row["global_details"]["country"] != "KR"
        and row["global_details"]["status"] in ACTIVE
    ]
    sync = {"configured": False, "dry_run": True, "new": len(valid),
            "target": "local inventory only; run export_global.py for the staging plan"}
    return {"sources": reports, "enrichment": dict(counters), "status_changes": len(changed),
            "summary": _summary(scoped), "held_without_official_url": sum(not row["global_details"]["official_verified"] for row in scoped), "supabase": sync}
