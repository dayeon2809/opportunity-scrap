"""Publish eligible domestic drafts whose stored review and verification both passed.

Run without --apply to inspect the plan. Validation of field shapes alone cannot
change an item's review status. A publishing transaction locks the source table
while rechecking the plan and records a private recovery manifest before commit.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.validate import domestic_status, validate_opportunity


def plan(rows, now):
    def identity(row):
        return row["normalized_title"], row["normalized_organization"]

    duplicates = Counter(identity(row) for row in rows if row["publication_status"] in {"draft", "published"})
    reasons, eligible = Counter(), []
    for row in rows:
        if row["publication_status"] != "draft":
            continue
        normalized = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in row.items()}
        problems = validate_opportunity(normalized)
        if row["review_status"] != "approved" or row["is_verified"] is not True:
            problems.append("awaiting_verified_review")
        if not all(identity(row)) or duplicates[identity(row)] > 1:
            problems.append("ambiguous_identity")
        if not row["region"]:
            problems.append("missing_region")
        if domestic_status(normalized, now) not in {"open", "rolling"}:
            problems.append("expired_or_no_deadline")
        if row["lifecycle_status"] not in {"open", "upcoming"}:
            problems.append("lifecycle")
        if problems:
            reasons.update(problems)
        else:
            eligible.append(row)
    return eligible, reasons


def main():
    import psycopg
    from psycopg.rows import dict_row
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        if args.apply:
            conn.execute("SET LOCAL lock_timeout = '3s'")
            conn.execute("LOCK TABLE public.opportunities IN SHARE ROW EXCLUSIVE MODE")
        else:
            conn.execute("SET TRANSACTION READ ONLY")
        rows = conn.execute("""SELECT id, source, external_id, title, organization, normalized_title,
            normalized_organization, source_url, application_url, original_publisher_url, art_genres,
            opportunity_type, application_start_at, deadline, region, lifecycle_status, review_status,
            publication_status, is_verified, updated_at, raw_data FROM public.opportunities
            WHERE publication_status IN ('draft','published')""").fetchall()
        now = conn.execute("SELECT clock_timestamp() AS now").fetchone()["now"]
        eligible, reasons = plan(rows, now)
        print(json.dumps({"candidates": sum(r["publication_status"] == "draft" for r in rows),
                          "pass": len(eligible), "excluded": reasons}, ensure_ascii=False))
        if not args.apply or not eligible:
            return
        args.backup_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.backup_dir,
                                prefix="domestic-publish-", suffix=".json", delete=False) as backup:
            json.dump([{"id": str(r["id"]), "publication_status": r["publication_status"],
                        "updated_at": r["updated_at"].isoformat()} for r in eligible], backup)
            backup.flush()
            os.fsync(backup.fileno())
        published = conn.execute("""UPDATE public.opportunities
            SET publication_status='published', updated_at=clock_timestamp()
            WHERE id=ANY(%s) AND publication_status='draft' AND review_status='approved' AND is_verified
            AND deadline > clock_timestamp()""", ([r["id"] for r in eligible],)).rowcount
        if published != len(eligible):
            raise ValueError("Draft eligibility changed during publication. Transaction rolled back.")
        conn.commit()
        print(json.dumps({"published": published, "backup": backup.name}))


if __name__ == "__main__":
    main()
