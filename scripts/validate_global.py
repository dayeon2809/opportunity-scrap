import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.global_audit import audit_rows
from core.global_store import init_global, save_audit, stored_global
from crawlers.global_sources import registry


def main():
    parser = argparse.ArgumentParser(description="Revalidate the saved global inventory against public sources.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8, choices=range(1, 13))
    parser.add_argument("--delay", type=float, default=1.0)
    args = parser.parse_args()
    if not 0.8 <= args.delay <= 60:
        parser.error("--delay must be between 0.8 and 60 seconds")
    init_global()
    entries = registry()
    rows = stored_global(tuple(entries))
    if not rows:
        parser.error("SQLite contains no stored global opportunities.")
    report = audit_rows(rows, entries, workers=args.workers, delay=args.delay)
    report["audit_id"] = save_audit(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"checked_at": report["checked_at"], **report["summary"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
