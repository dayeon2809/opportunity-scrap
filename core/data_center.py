"""Bounded PostgreSQL reads for internal POPOK data dashboards."""
import hmac
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, LifoQueue
from threading import BoundedSemaphore, Lock
from time import monotonic

SQL_DIR = Path(__file__).resolve().parents[1] / "postgres" / "data_center"
SECTIONS = ("overview", "opportunities", "sources", "crawl", "database")
FILTERS = ("q", "scope", "country", "genre", "unit", "type", "eligible", "funded", "detail")
CACHE_SECONDS = 30
EXPORT_INTERVAL = 3


class Busy(Exception):
    pass


class ExportLimited(Exception):
    pass


class DataCenter:
    def __init__(self, dsn, token, environment, *, capacity=3, clock=monotonic, connect=None):
        if environment not in {"development", "staging", "production"}:
            raise ValueError("Set DATA_CENTER_ENVIRONMENT explicitly")
        if not token or len(token) < 32:
            raise ValueError("DATA_CENTER_READ_TOKEN requires at least 32 characters")
        self.dsn, self.token, self.environment = dsn, token, environment
        self.clock, self.connect = clock, connect
        self.idle = LifoQueue(capacity)
        self.slots = BoundedSemaphore(capacity)
        self.guard = Lock()
        self.cache = {}
        self.last_export = float("-inf")
        catalog = (SQL_DIR / "catalog.sql").read_text().strip()
        self.queries = {}
        for section in SECTIONS:
            query = (SQL_DIR / f"{section}.sql").read_text().strip()
            if section in {"overview", "opportunities"}:
                query = f"{catalog}\n{query}"
            if section == "database":
                query = f"{catalog}\n{query}"
            self.queries[section] = query

    def authorized(self, supplied):
        return hmac.compare_digest(supplied.encode(), f"Bearer {self.token}".encode())

    @contextmanager
    def connection(self):
        if not self.slots.acquire(timeout=0.6):
            raise Busy()
        conn = None
        try:
            try:
                conn = self.idle.get_nowait()
            except Empty:
                if self.connect is None:
                    from psycopg import connect
                else:
                    connect = self.connect
                conn = connect(
                    self.dsn, connect_timeout=2, autocommit=True, application_name="popok-data-center",
                    options="-c default_transaction_read_only=on -c statement_timeout=3200 -c lock_timeout=600",
                )
            yield conn
        except BaseException:
            if conn is not None:
                conn.close()
                conn = None
            raise
        finally:
            if conn is not None:
                self.idle.put_nowait(conn)
            self.slots.release()

    def read(self, section, args):
        export = args.get("export", ["0"]) == ["1"]
        if section not in self.queries or export and section != "opportunities":
            raise ValueError("Unknown section")
        limit = 1000 if export else 25
        offset = 0 if export else int(args.get("offset", ["0"])[0])
        if not 0 <= offset <= 24975 or offset % 25:
            raise ValueError("Invalid offset")
        params = {key: args.get(key, [""])[0].strip()[:120] for key in FILTERS}
        params.update(environment=self.environment, limit=limit, offset=offset)
        cacheable = section in {"overview", "database"}
        with self.guard:
            now = self.clock()
            if export:
                if now - self.last_export < EXPORT_INTERVAL:
                    raise ExportLimited()
                self.last_export = now
            cached = self.cache.get(section)
            if cacheable and cached and cached[0] > now:
                return cached[1]
        with self.connection() as conn, conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            data, = conn.execute(self.queries[section], params).fetchone()
        payload = {"schema_version": 1, "environment": self.environment, "section": section, "transaction_read_only": "on", "data": data}
        if cacheable:
            with self.guard:
                self.cache[section] = (self.clock() + CACHE_SECONDS, payload)
        return payload
