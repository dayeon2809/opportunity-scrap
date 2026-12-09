import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.global_stage import export_audit, staging_batch, staging_plan
from core.global_store import init_global, load_audit


def main():
    parser = argparse.ArgumentParser(description="Export locally audited opportunities. Never contacts Supabase.")
    parser.add_argument("--audit-id")
    parser.add_argument("--active-only", action="store_true")
    parser.add_argument("--format", choices=("json", "staging-plan", "staging-batch"), default="json")
    parser.add_argument("--existing", type=Path, help="Optional local staging snapshot for a dry-run comparison.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.existing and args.format != "staging-plan":
        parser.error("--existing is only valid with --format staging-plan")
    init_global()
    _, report = load_audit(args.audit_id)
    if not report:
        parser.error("No matching local audit. Run scripts/validate_global.py first.")
    export = export_audit(report, active_only=args.active_only or args.format != "json")
    schema = ROOT / "schemas" / "global-opportunities.v1.schema.json"
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")), format_checker=FormatChecker()).validate(export)
    if args.format == "staging-plan":
        snapshot = json.loads(args.existing.read_text(encoding="utf-8")) if args.existing else None
        export = staging_plan(export, existing=snapshot)
    elif args.format == "staging-batch":
        export = staging_batch(export)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(export, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.format == "staging-plan":
        print(json.dumps(export["counts"], sort_keys=True))
    elif args.format == "staging-batch":
        print(json.dumps({"prepared": len(export)}))
    else:
        print(json.dumps({"exported": len(export["records"]), "checked_at": export["checked_at"]}))


if __name__ == "__main__":
    main()
