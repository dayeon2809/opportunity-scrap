"""Private inventory connections and explicit publication sinks."""

import os
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SQLiteAdapter:
    name = "sqlite"

    def __init__(self, path):
        self.path = Path(path)

    def connect(self, *, read_only=False):
        if read_only:
            conn = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn


class PostgreSQLSession:
    """Bind the placeholders used by the inventory's own SQL statements."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, statement, values=None):
        return self.connection.execute(statement.replace("?", "%s") if values is not None else statement, values)

    def executemany(self, statement, values):
        with self.connection.cursor() as cursor:
            cursor.executemany(statement.replace("?", "%s"), values)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type:
            self.connection.rollback()
        else:
            self.connection.commit()

    def close(self):
        self.connection.close()


class PostgreSQLAdapter:
    name = "postgresql"

    def __init__(self, dsn):
        if not dsn:
            raise ValueError("DATABASE_URL is required for the PostgreSQL inventory")
        self.dsn = dsn

    def raw(self, *, autocommit=False):
        import psycopg

        return psycopg.connect(self.dsn, autocommit=autocommit, connect_timeout=5)

    def connect(self):
        from psycopg.rows import dict_row

        conn = self.raw()
        conn.row_factory = dict_row
        try:
            conn.execute("SET search_path TO opportunity_inventory, pg_catalog")
            conn.execute("SET popok.parser_version TO 'opportunity-scrap-v1'")
        except Exception:
            conn.close()
            raise
        return PostgreSQLSession(conn)

    def initialize(self):
        with self.raw() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(780687489)")
            conn.execute((ROOT / "postgres/inventory.sql").read_text(encoding="utf-8"))

    def record_daily(self, report):
        from psycopg.types.json import Jsonb

        with self.raw() as conn:
            conn.execute(
                "INSERT INTO opportunity_inventory.daily_run_reports (started_at, finished_at, report) VALUES (%s,%s,%s)",
                (report["started_at"], report["finished_at"], Jsonb(report)),
            )

    @contextmanager
    def daily_lock(self):
        with self.raw(autocommit=True) as conn:
            acquired = conn.execute("SELECT pg_try_advisory_lock(780687490)").fetchone()[0]
            yield acquired


class SupabaseAdapter:
    """The private inventory stays local. The separate sink requires an explicit call."""

    def __init__(self):
        from supabase import create_client
        from core.config import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_URL

        if not (SUPABASE_SERVICE_ROLE_KEY and SUPABASE_URL):
            raise ValueError("Supabase staging credentials are required")
        self.client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

    def stage(self, batch_id, batch):
        return self.client.rpc("stage_global_opportunity_batch", {"id": batch_id, "batch": batch}).execute().data


@lru_cache
def selected_backend():
    backend = os.getenv("DATABASE_BACKEND", "sqlite").lower()
    if backend in {"sqlite", "supabase"}:
        return "sqlite"
    if backend != "postgresql":
        raise ValueError("DATABASE_BACKEND must be sqlite, postgresql or supabase")
    from psycopg import OperationalError

    try:
        with PostgreSQLAdapter(os.getenv("DATABASE_URL")).raw() as conn:
            conn.execute("SELECT 1")
    except (OperationalError, ValueError):
        if os.getenv("DATABASE_FALLBACK") != "sqlite":
            raise
        return "sqlite"
    return "postgresql"


def inventory(path):
    if selected_backend() == "postgresql":
        return PostgreSQLAdapter(os.getenv("DATABASE_URL"))
    return SQLiteAdapter(path)


@lru_cache
def initialize_postgres(dsn):
    PostgreSQLAdapter(dsn).initialize()
