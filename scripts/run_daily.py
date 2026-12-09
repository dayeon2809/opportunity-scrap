"""Run private collection and audit under one per-database lock."""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import SQLITE_PATH
from core.global_dates import KST
from core.global_reporting import active_summary, audit_changes, audit_events
from core.global_stage import export_audit
from core.global_store import init_global, load_audit, source_states
from core.sqlite_store import connection
from core.inventory_adapter import inventory, selected_backend


def run_step(directory, step, script, *args):
    output = directory / f"{step}.json"
    env = {
        **os.environ, "SQLITE_PATH": str(SQLITE_PATH.resolve()), "OPPORTUNITY_FACTS_ONLY": "true",
        "SUPABASE_URL": "", "SUPABASE_SERVICE_ROLE_KEY": "", "OPENAI_API_KEY": "",
        "DATABASE_BACKEND": selected_backend(), "DATABASE_FALLBACK": "",
    }
    with (directory / f"{step}.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / script), *args, "--output", str(output)],
            env=env, stdout=log, stderr=subprocess.STDOUT,
        )
    try:
        return result.returncode, json.loads(output.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return result.returncode or 1, None


def daily(args, directory, started_at):
    init_global()
    _, previous = load_audit()
    limits = ("--max-pages", str(args.max_pages), "--limit", str(args.limit), "--workers", str(args.workers))
    collect_exit, collection = run_step(
        directory, "collection", "update_opportunities.py", "--source", "all", "--dry-run", *limits,
    )
    retry_exit, retry = None, None
    if collect_exit == 1 and collection:
        retry_exit, retry = run_step(
            directory, "retry", "update_opportunities.py", "--source", "all", "--dry-run", "--retry-failed", *limits,
        )
    audit_exit, audit = run_step(directory, "audit", "validate_global.py", "--workers", str(args.workers))
    health = source_states()
    attempts = {}
    for run in (collection, retry):
        if run:
            for item in (*run["reports"], *run["global"]["sources"]):
                attempts[item["source"]] = health[item["source"]]["outcome"]
    failed = sorted(source for source, state in attempts.items() if state in {"failed", "partial"})
    with closing(connection()) as db:
        domestic = db.execute("SELECT count(*) AS total FROM opportunities WHERE source IN ('artmore', 'artnuri')").fetchone()["total"]
    changes = audit_changes(previous, audit) if audit else None
    if changes is not None:
        (directory / "changes.json").write_text(json.dumps(changes, indent=2) + "\n")
    verified = export_audit(audit, active_only=True)["records"] if audit else []
    finished_at = datetime.now(KST)
    return {
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "elapsed_seconds": round((finished_at - started_at).total_seconds(), 2),
        "api_usage": {"ai_requests": 0, "cost_usd": "0.00"},
        "events": audit_events(previous, audit, changes) if audit else None,
        "collection_exit": collect_exit, "retry_exit": retry_exit, "audit_exit": audit_exit,
        "domestic_inventory": domestic, "source_outcomes": attempts, "failed_sources": failed,
        "global_inventory": audit["summary"]["reviewed"] if audit else None,
        "active": active_summary(verified) if audit else None,
        "changes": len(changes) if changes is not None else None,
        "ok": bool(collection and audit and not audit_exit and not failed and not retry_exit and any(
            state in {"collected", "empty"} for state in attempts.values()
        )),
    }



@contextmanager
def sqlite_lock():
    lock = Path(f"{SQLITE_PATH.resolve()}.daily.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=ROOT / "reports" / "daily")
    parser.add_argument("--max-pages", type=int, default=2, choices=range(1, 21), metavar="1..20")
    parser.add_argument("--limit", type=int, default=12, choices=range(1, 201), metavar="1..200")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9), metavar="1..8")
    args = parser.parse_args()
    os.umask(0o077)
    adapter = inventory(SQLITE_PATH)
    lock = adapter.daily_lock() if adapter.name == "postgresql" else sqlite_lock()
    with lock as acquired:
        if not acquired:
            print("Daily collection already running for this database.")
            return 75
        now = datetime.now(KST)
        args.reports.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix=f"{now:%Y-%m-%dT%H%M%S%z}-", dir=args.reports))
        report = daily(args, directory, now)
        payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        with tempfile.NamedTemporaryFile(dir=args.reports, prefix=".latest-", delete=False, mode="w", encoding="utf-8") as file:
            file.write(payload)
        (directory / "daily.json").write_text(payload, encoding="utf-8")
        Path(file.name).replace(args.reports / "latest.json")
        if adapter.name == "postgresql":
            adapter.record_daily(report)
    print(payload, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
