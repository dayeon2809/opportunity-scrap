import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_TABLE, SUPABASE_URL
from core.normalize import compute_lifecycle_status

# 기존에 크롤러가 lifecycle_status를 한 번만 쓰고 그 뒤로 갱신하지 않아 (core/supabase_sync.py의
# MUTABLE_COLUMNS에 없었음) 마감된 공고가 계속 "open"으로 남아있던 실제 데이터 문제를 고치는
# 1회성 유지보수 스크립트. 재스크랩을 기다리지 않고 기존 행을 직접 재계산한다.
# 기본은 dry-run(건수만 출력) — 실제로 쓰려면 --apply를 명시해야 한다.


def main():
    parser = argparse.ArgumentParser(description="기존 opportunities 행의 lifecycle_status를 deadline 기준으로 재계산한다.")
    parser.add_argument("--apply", action="store_true", help="실제로 Supabase에 반영 (기본은 dry-run)")
    args = parser.parse_args()

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        print(json.dumps({"configured": False}))
        return

    from supabase import create_client

    client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    rows = client.table(SUPABASE_TABLE).select("id,source,external_id,application_start_at,deadline,lifecycle_status").execute().data or []

    changes = []
    for row in rows:
        correct = compute_lifecycle_status(row.get("application_start_at"), row.get("deadline"))
        if correct != row.get("lifecycle_status"):
            changes.append({"id": row["id"], "source": row["source"], "external_id": row["external_id"], "from": row.get("lifecycle_status"), "to": correct})

    if args.apply:
        for change in changes:
            client.table(SUPABASE_TABLE).update({"lifecycle_status": change["to"]}).eq("id", change["id"]).execute()

    print(json.dumps({
        "mode": "apply" if args.apply else "dry-run",
        "totalRows": len(rows),
        "changedCount": len(changes),
        "changesSample": changes[:10],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
