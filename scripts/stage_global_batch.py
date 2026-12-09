"""Validate a staging batch and optionally send it to the configured Supabase RPC."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jsonschema import Draft202012Validator

from core.config import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL
from core.global_opportunity import ACTIVE


def batches(rows, batch_size):
    schema = json.loads((ROOT / "schemas/global-opportunities.v1.schema.json").read_text())
    checker = Draft202012Validator({**schema["properties"]["records"]["items"], "$defs": schema["$defs"]})
    identities, official_keys = set(), set()
    if not isinstance(rows, list):
        raise ValueError("A staging batch must be a JSON array")
    for item in rows:
        row = item["payload"]
        checker.validate(row)
        key = (row["source"], row["external_id"])
        identity = row["official_key"]
        if (key in identities or identity in official_keys or row["status"] not in ACTIVE
                or row.get("quality", {}).get("official") != "verified"
                or any(item[field] != row[field] for field in ("source", "external_id", "official_key"))):
            raise ValueError("Duplicate, inactive, unverified or inconsistent staging record")
        identities.add(key)
        official_keys.add(identity)

    ordered = sorted(rows, key=lambda item: (item["source"], item["external_id"]))
    for offset in range(0, len(ordered), batch_size):
        subset = ordered[offset:offset + batch_size]
        digest = hashlib.sha256(json.dumps(subset, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        yield str(uuid5(NAMESPACE_URL, f"popok-global-stage:{digest}")), subset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write review drafts to the configured Supabase staging RPC")
    parser.add_argument("--batch-size", type=int, default=100, choices=range(1, 201), metavar="1..200")
    parser.add_argument("--report", type=Path, required=True, help="Create a new local execution log")
    args = parser.parse_args()
    plan = list(batches(json.loads(args.batch.read_text()), args.batch_size))
    client = None
    if args.apply:
        if not (SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY):
            parser.error("--apply requires Supabase credentials")
        from supabase import create_client

        client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    os.umask(0o077)
    with args.report.open("x", encoding="utf-8") as report:
        for batch_id, rows in plan:
            result = {"batch_id": batch_id, "requested": len(rows)}
            try:
                if client:
                    result["result"] = client.rpc("stage_global_opportunity_batch", {"id": batch_id, "batch": rows}).execute().data
                else:
                    result["result"] = "dry_run"
            except Exception as error:
                result["error"] = type(error).__name__
                report.write(json.dumps(result) + "\n")
                return 1
            report.write(json.dumps(result) + "\n")
            report.flush()
    print(json.dumps({"batches": len(plan), "rows": sum(len(rows) for _, rows in plan), "applied": args.apply}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
