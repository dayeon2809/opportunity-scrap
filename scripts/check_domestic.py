"""국내 기회 자동 CHECK: 미공개 공고를 재검증해 통과한 것만 공개한다(기본은 점검만, --apply로 반영).

검증: 필수 정보·URL·기간(core.validate), 마감 지남/마감일 없음, 공개된 공고와 중복, 진행 상태, 지역 누락.
실패 항목만 제외하고 통과분을 공개한다. 반영 전 이전 상태를 JSON 백업으로 남긴다(복구 가능).
사용: DATABASE_URL=... python scripts/check_domestic.py [--apply] [--backup-dir DIR]
"""
import argparse, collections, datetime as dt, json, os, pathlib, sys
import psycopg
from psycopg.rows import dict_row

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from core.validate import validate_opportunity

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
parser.add_argument("--backup-dir", type=pathlib.Path, default=pathlib.Path("reports"))
args = parser.parse_args()
with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as c:
    rows = c.execute("select * from public.opportunities where publication_status<>'published' or review_status<>'approved'").fetchall()
    keyset = {(r["normalized_title"], r["normalized_organization"]) for r in c.execute("select normalized_title, normalized_organization from public.opportunities where publication_status='published'").fetchall()}
    now = c.execute("select now()").fetchone()["now"]
    out = collections.Counter(); ok = []
    for r in rows:
        d = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r.items()}
        reasons = validate_opportunity(d)
        if r["deadline"] is None or r["deadline"] < now: reasons.append("expired_or_no_deadline")
        if (r["normalized_title"], r["normalized_organization"]) in keyset: reasons.append("duplicate_of_published")
        if r["lifecycle_status"] not in ("open", "upcoming"): reasons.append("lifecycle")
        if not r["region"]: reasons.append("missing_region")
        for x in reasons: out[x] += 1
        if not reasons: ok.append(r)
    print(json.dumps({"candidates": len(rows), "pass": len(ok), "excluded": dict(out)}, ensure_ascii=False))
    if args.apply and ok:
        args.backup_dir.mkdir(parents=True, exist_ok=True)
        backup = args.backup_dir / f"domestic-publish-{dt.date.today()}.json"
        backup.write_text(json.dumps([{"id": str(r["id"]), "review_status": r["review_status"], "publication_status": r["publication_status"], "is_verified": r["is_verified"]} for r in ok], ensure_ascii=False))
        n = c.execute("update public.opportunities set review_status='approved', publication_status='published', is_verified=true, updated_at=now() where id = any(%s) and publication_status<>'published'", ([r["id"] for r in ok],)).rowcount
        c.commit()
        print(json.dumps({"published": n, "backup": str(backup)}))
