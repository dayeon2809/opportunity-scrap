import json
from datetime import datetime, timezone
from contextlib import closing

from core.sqlite_store import SQLITE_PATH, connection, init_db
from core.inventory_adapter import inventory


def init_global():
    init_db()
    if inventory(SQLITE_PATH).name == "postgresql":
        return
    with closing(connection()) as conn, conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS global_source_runs (
                source TEXT PRIMARY KEY,
                last_run_at TEXT NOT NULL,
                last_success_at TEXT,
                recent_count INTEGER NOT NULL,
                consecutive_failures INTEGER NOT NULL,
                outcome TEXT NOT NULL,
                last_error TEXT
            );
            CREATE TABLE IF NOT EXISTS global_validation_runs (
                id TEXT PRIMARY KEY,
                checked_at TEXT NOT NULL,
                report_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS global_enrichments (
                content_hash TEXT PRIMARY KEY,
                result_json TEXT NOT NULL
            );
        """)


def source_states():
    with closing(connection()) as conn:
        return {row["source"]: {key: value.isoformat() if isinstance(value, datetime) else value
                                for key, value in dict(row).items()}
                for row in conn.execute("SELECT * FROM global_source_runs")}


def finish_source(source, outcome, count=0, error=None):
    now = datetime.now(timezone.utc).isoformat()
    successful = outcome in {"collected", "empty"}
    with closing(connection()) as conn, conn:
        conn.execute("""
            INSERT INTO global_source_runs VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source) DO UPDATE SET
              last_run_at = excluded.last_run_at,
              last_success_at = coalesce(excluded.last_success_at, global_source_runs.last_success_at),
              recent_count = excluded.recent_count,
              consecutive_failures = CASE WHEN excluded.consecutive_failures = 0 THEN 0
                                          ELSE global_source_runs.consecutive_failures + 1 END,
              outcome = excluded.outcome, last_error = excluded.last_error
        """, (source, now, now if successful else None, count, int(not successful), outcome, error))


def _json(value):
    return json.loads(value) if isinstance(value, str) else value


def get_enrichment(content_hash):
    with closing(connection()) as conn:
        result = conn.execute("SELECT result_json FROM global_enrichments WHERE content_hash = ?", (content_hash,)).fetchone()
    return _json(result["result_json"]) if result else None


def save_enrichment(content_hash, result):
    with closing(connection()) as conn, conn:
        conn.execute("INSERT INTO global_enrichments VALUES (?, ?) ON CONFLICT DO NOTHING",
                     (content_hash, json.dumps(result, ensure_ascii=False)))


def stored_global(sources):
    if not sources:
        return []
    placeholders = ",".join("?" for _ in sources)
    with closing(connection()) as conn:
        results = conn.execute(f"""
            SELECT normalized_json, first_seen_at, last_seen_at
            FROM opportunities WHERE source IN ({placeholders})
        """, tuple(sources)).fetchall()
    rows = []
    for result in results:
        row = _json(result["normalized_json"])
        if "global_details" in row:
            seen = {key: result[key].isoformat() if isinstance(result[key], datetime) else result[key]
                    for key in ("first_seen_at", "last_seen_at")}
            rows.append({**row, **seen})
    return rows


def save_refreshed_rows(rows):
    with closing(connection()) as conn, conn:
        from core.global_opportunity import ACTIVE
        for row in rows:
            key = (row["source"], row["external_id"])
            existing = conn.execute("SELECT validation_errors,last_seen_at FROM opportunities WHERE source=? AND external_id=?", key).fetchone()
            if existing is None:
                continue
            errors = [reason for reason in _json(existing["validation_errors"]) if not reason.startswith("application:")]
            status = row["global_details"]["status"]
            if status not in ACTIVE:
                errors.append("application:" + status)
            conn.execute("UPDATE opportunities SET normalized_json=?,validation_errors=? WHERE source=? AND external_id=? AND last_seen_at=?",
                         (json.dumps(row, ensure_ascii=False), json.dumps(errors), *key, row["last_seen_at"]))


def save_audit(report):
    from uuid import uuid4

    audit_id = str(uuid4())
    with closing(connection()) as conn, conn:
        conn.execute("""INSERT INTO global_validation_runs (id, checked_at, report_json)
                        VALUES (?, ?, ?)""",
                     (audit_id, report["checked_at"], json.dumps(report, ensure_ascii=False)))
    return audit_id


def load_audit(audit_id=None):
    with closing(connection()) as conn:
        if audit_id:
            row = conn.execute("SELECT id, report_json FROM global_validation_runs WHERE id = ?", (audit_id,)).fetchone()
        else:
            tie_break = "audit_order" if inventory(SQLITE_PATH).name == "postgresql" else "rowid"
            row = conn.execute(f"SELECT id, report_json FROM global_validation_runs ORDER BY checked_at DESC, {tie_break} DESC LIMIT 1").fetchone()
    return (row["id"], _json(row["report_json"])) if row else (None, None)
