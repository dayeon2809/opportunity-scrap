import argparse
import json
import sys
from datetime import datetime, timezone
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
#
# ⚠️ 2026-12-05 보강(실제 PR 검토에서 지적된 4가지):
# 1) PostgREST는 기본 1000행 제한이 있다 — select()에 .range()로 페이지네이션 없이 전체 조회
#    하면 행이 1000건을 넘는 순간부터 조용히 일부만 처리된다. 지금은 203행이라 안 걸렸지만
#    언제든 터질 수 있는 버그였다 — 페이지네이션을 실제로 구현한다.
# 2) --apply 직전에 현재 상태 전체를 백업 파일로 남긴다(실패 시 수동 롤백 가능하도록).
# 3) 변경 대상 전체 목록을 파일로 저장한다(표준출력은 샘플만 — 대량일 때 터미널이 감당 못 함).
# 4) 각 업데이트를 "읽었을 때의 이전 값"을 조건으로 건다(.eq("lifecycle_status", from)) —
#    그 사이에 다른 프로세스(관리자 검수 등)가 같은 행을 바꿨으면 조용히 덮어쓰지 않고
#    0행 갱신으로 끝나며, 그 충돌을 결과에 명시한다(동시 수정 방지).

PAGE_SIZE = 500


def fetch_all_rows(client):
    """PostgREST 기본 행 제한(보통 1000건)에 걸리지 않도록 페이지 단위로 전부 가져온다."""
    rows = []
    offset = 0
    while True:
        page = (
            client.table(SUPABASE_TABLE)
            .select("id,source,external_id,application_start_at,deadline,lifecycle_status")
            .range(offset, offset + PAGE_SIZE - 1)
            .execute()
            .data
            or []
        )
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return rows


def main():
    parser = argparse.ArgumentParser(description="기존 opportunities 행의 lifecycle_status를 deadline 기준으로 재계산한다.")
    parser.add_argument("--apply", action="store_true", help="실제로 Supabase에 반영 (기본은 dry-run)")
    args = parser.parse_args()

    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        print(json.dumps({"configured": False}))
        return

    from supabase import create_client

    client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    rows = fetch_all_rows(client)

    changes = []
    for row in rows:
        correct = compute_lifecycle_status(row.get("application_start_at"), row.get("deadline"))
        if correct != row.get("lifecycle_status"):
            changes.append({"id": row["id"], "source": row["source"], "external_id": row["external_id"], "from": row.get("lifecycle_status"), "to": correct})

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backups_dir = ROOT / "data" / "lifecycle_backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    changes_path = backups_dir / f"changes-{timestamp}.json"
    changes_path.write_text(json.dumps(changes, ensure_ascii=False, indent=2), encoding="utf-8")

    applied = []
    conflicts = []
    if args.apply:
        # 반영 직전 전체 현재 상태를 백업 — 실패 시 이 파일로 수동 롤백할 수 있다.
        backup_path = backups_dir / f"before-apply-{timestamp}.json"
        backup_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

        for change in changes:
            try:
                # 읽었을 때의 값을 조건으로 걸어 그 사이 다른 곳에서 바뀌었으면 덮어쓰지 않는다.
                result = (
                    client.table(SUPABASE_TABLE)
                    .update({"lifecycle_status": change["to"]})
                    .eq("id", change["id"])
                    .eq("lifecycle_status", change["from"])
                    .execute()
                )
                if result.data:
                    applied.append(change["id"])
                else:
                    conflicts.append(change["id"])  # 0행 갱신 = 그 사이 다른 값으로 이미 바뀜
            except Exception as err:  # noqa: BLE001 — 부분 실패도 계속 진행하고 끝에 모아서 보고
                conflicts.append({"id": change["id"], "error": str(err)})

    print(
        json.dumps(
            {
                "mode": "apply" if args.apply else "dry-run",
                "totalRows": len(rows),
                "changedCount": len(changes),
                "changesSample": changes[:10],
                "changesFile": str(changes_path),
                "appliedCount": len(applied),
                "conflictOrFailedCount": len(conflicts),
                "conflictsOrFailed": conflicts[:10],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if conflicts:
        print(f"⚠️ {len(conflicts)}건은 충돌(동시 수정) 또는 실패로 반영되지 않음 — 다시 실행하면 그 시점 기준으로 재시도됨(멱등).", file=sys.stderr)


if __name__ == "__main__":
    main()
