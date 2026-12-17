import json
from contextlib import closing
from datetime import datetime, timezone

from core.config import SQLITE_PATH
from core.inventory_adapter import PostgreSQLAdapter, inventory, initialize_postgres


def connection():
    return inventory(SQLITE_PATH).connect()


def init_db():
    adapter = inventory(SQLITE_PATH)
    if isinstance(adapter, PostgreSQLAdapter):
        initialize_postgres(adapter.dsn)
        return
    with closing(adapter.connect()) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS opportunities (
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                title TEXT NOT NULL,
                organization TEXT NOT NULL,
                source_url TEXT NOT NULL,
                normalized_json TEXT NOT NULL,
                raw_json TEXT NOT NULL,
                validation_errors TEXT NOT NULL DEFAULT '[]',
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                PRIMARY KEY (source, external_id)
            )
        """)


def save_rows(rows: list[dict], raw_by_key: dict[tuple[str, str], dict], errors_by_key: dict[tuple[str, str], list[str]]) -> int:
    init_db()
    now = datetime.now(timezone.utc).isoformat()
    with closing(connection()) as conn, conn:
        for row in rows:
            key = (row["source"], row["external_id"])
            conn.execute("""
                INSERT INTO opportunities (source, external_id, title, organization, source_url, normalized_json, raw_json, validation_errors, first_seen_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source, external_id) DO UPDATE SET
                    title=excluded.title, organization=excluded.organization, source_url=excluded.source_url,
                    normalized_json=excluded.normalized_json, raw_json=excluded.raw_json,
                    validation_errors=excluded.validation_errors, last_seen_at=excluded.last_seen_at
            """, (*key, row["title"], row["organization"], row["source_url"], json.dumps(row, ensure_ascii=False), json.dumps(raw_by_key.get(key, row), ensure_ascii=False), json.dumps(errors_by_key.get(key, []), ensure_ascii=False), now, now))
    return len(rows)



def refresh_domestic_candidates(sources, now):
    """Age saved records without changing original facts, audit dates or editorial history."""
    from core.validate import domestic_status
    changed = 0
    with closing(connection()) as conn, conn:
        for source in sources:
            records = conn.execute("SELECT external_id,normalized_json,validation_errors,last_seen_at FROM opportunities WHERE source=?", (source,)).fetchall()
            for result in records:
                stored = result["normalized_json"]
                row = json.loads(stored) if isinstance(stored, str) else stored
                state = domestic_status(row, now)
                old = result["validation_errors"]
                old = json.loads(old) if isinstance(old, str) else old
                errors = [reason for reason in old if not reason.startswith("application:")]
                if state not in {"open", "rolling"}:
                    errors.append("application:" + state)
                if errors == old and (row.get("raw_data") or {}).get("application_status") == state:
                    continue
                row["raw_data"] = {**(row.get("raw_data") or {}), "application_status": state}
                changed += conn.execute("UPDATE opportunities SET normalized_json=?,validation_errors=? WHERE source=? AND external_id=? AND last_seen_at=?",
                    (json.dumps(row, ensure_ascii=False), json.dumps(errors), source, result["external_id"], result["last_seen_at"])).rowcount
    return changed
