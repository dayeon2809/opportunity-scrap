"""Copy a read-only SQLite snapshot into the separate PostgreSQL inventory."""

import argparse
import hashlib
import json
import os
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.inventory_adapter import PostgreSQLAdapter, SQLiteAdapter
from crawlers.global_sources import registry

TABLES = {
    "opportunities": (
        ("source", "external_id"),
        ("source", "external_id", "title", "organization", "source_url", "normalized_json", "raw_json",
         "validation_errors", "first_seen_at", "last_seen_at"),
    ),
    "global_source_runs": (
        ("source",), ("source", "last_run_at", "last_success_at", "recent_count", "consecutive_failures",
                      "outcome", "last_error"),
    ),
    "global_validation_runs": (("id",), ("id", "checked_at", "report_json")),
    "global_enrichments": (("content_hash",), ("content_hash", "result_json")),
}
TIMESTAMPS = {"first_seen_at", "last_seen_at", "last_run_at", "last_success_at", "checked_at"}


def parsed(column, value):
    if column.endswith("_json") or column == "validation_errors":
        return json.loads(value)
    if column in TIMESTAMPS and value is not None:
        timestamp = datetime.fromisoformat(value)
        if timestamp.tzinfo is None:
            raise ValueError(f"Missing time zone in {column}")
        return timestamp
    return value


def plans(snapshot, batch_size):
    with closing(SQLiteAdapter(snapshot).connect(read_only=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("SQLite snapshot did not pass integrity check")
        available = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "opportunities" not in available:
            raise ValueError("SQLite snapshot has no opportunities table")
        for table, (key, columns) in TABLES.items():
            if table not in available:
                continue
            order = "rowid" if table == "global_validation_runs" else ", ".join(key)
            source = db.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY {order}")
            number = 0
            identities = set()
            while rows := source.fetchmany(batch_size):
                keys = [tuple(row[k] for k in key) for row in rows]
                if len(keys) != len(set(keys)) or identities.intersection(keys):
                    raise ValueError(f"Duplicate identities in {table} batch {number + 1}")
                identities.update(keys)
                number += 1
                yield table, number, columns, [tuple(parsed(col, row[col]) for col in columns) for row in rows]


def apply_snapshot(snapshot, target, batch_size):
    from psycopg import sql
    from psycopg.types.json import Jsonb

    with snapshot.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    # Validate the entire snapshot before touching the destination.
    for _ in plans(snapshot, batch_size):
        pass
    target.initialize()
    counts = {}
    with target.raw() as conn:
        conn.execute("SET search_path TO opportunity_inventory, pg_catalog")
        conn.execute("SELECT pg_advisory_xact_lock(780687491)")
        for name, entry in registry().items():
            conn.execute("INSERT INTO source_registry VALUES (%s,%s) ON CONFLICT DO NOTHING", (name, Jsonb(entry)))
        for table, batch, columns, rows in plans(snapshot, batch_size):
            key = TABLES[table][0]
            identifiers = sql.SQL(", ").join(map(sql.Identifier, columns))
            placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in columns)
            statement = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
                sql.Identifier(table), identifiers, placeholders,
            )
            lookup = sql.SQL("SELECT {} FROM {} WHERE {}").format(
                identifiers, sql.Identifier(table),
                sql.SQL(" AND ").join(sql.SQL("{} = %s").format(sql.Identifier(col)) for col in key),
            )
            inserted = 0
            for row in rows:
                values = tuple(Jsonb(v) if isinstance(v, (dict, list)) else v for v in row)
                inserted += conn.execute(statement, values).rowcount
                record_key = tuple(row[columns.index(col)] for col in key)
                existing = conn.execute(lookup, record_key).fetchone()
                if existing != row:
                    raise ValueError(f"Conflicting content in {table} batch {batch}. Transaction rolled back.")
            conn.execute(
                "INSERT INTO migration_batches VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (digest, table, batch, len(rows), inserted),
            )
            count = counts.setdefault(table, {"verified": 0, "inserted": 0})
            count["verified"] += len(rows)
            count["inserted"] += inserted
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite", type=Path)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--batch-size", type=int, default=100, choices=range(1, 501), metavar="1..500")
    args = parser.parse_args()
    if args.apply and (not args.backup or not os.getenv("DATABASE_URL")):
        parser.error("--apply requires a separate --backup and DATABASE_URL")
    if not args.sqlite.is_file():
        parser.error("SQLite source does not exist")
    os.umask(0o077)
    snapshot = args.sqlite
    if args.backup:
        # Exclusive creation prevents replacing the source or a previous backup.
        with args.backup.open("xb"):
            pass
        with closing(SQLiteAdapter(args.sqlite).connect(read_only=True)) as source, closing(
            SQLiteAdapter(args.backup).connect()
        ) as target:
            source.backup(target)
        snapshot = args.backup
    if args.apply:
        print(json.dumps(apply_snapshot(snapshot, PostgreSQLAdapter(os.environ["DATABASE_URL"]), args.batch_size)))
        return
    summary = {}
    with closing(SQLiteAdapter(snapshot).connect(read_only=True)) as conn:
        print_schema = [row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table, _, _, rows in plans(snapshot, args.batch_size):
        summary[table] = summary.get(table, 0) + len(rows)
    print(json.dumps({"mode": "dry-run", "tables": print_schema, "validated": summary}))


if __name__ == "__main__":
    main()
