import concurrent.futures
import json
import os
import secrets
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import urlencode
from contextlib import closing
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from core.inventory_adapter import PostgreSQLAdapter, selected_backend
from scripts.migrate_inventory import apply_snapshot, plans
from scripts.preview_api import handler

URL = os.getenv("TEST_DATABASE_URL")
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(URL, "requires an isolated PostgreSQL test database")
class PostgresIntegrationTest(unittest.TestCase):
    def test_private_inventory_import_replay_and_public_api(self):
        import psycopg
        from psycopg.conninfo import make_conninfo
        from core import global_store, sqlite_store

        adapter = PostgreSQLAdapter(URL)
        stamp = datetime.now(timezone.utc).isoformat()
        with adapter.daily_lock() as acquired, adapter.daily_lock() as competing:
            self.assertTrue(acquired)
            self.assertFalse(competing)
        with tempfile.TemporaryDirectory() as private:
            file = Path(private) / "inventory.sqlite"
            selected_backend.cache_clear()
            with patch.dict(os.environ, {"DATABASE_BACKEND": "sqlite"}), patch.object(sqlite_store, "SQLITE_PATH", file):
                global_store.init_global()
                sqlite_store.save_rows([{"source": "fixture", "external_id": "fixture", "source_url": "https://example.test/fixture",
                                         "title": "국내 테스트", "organization": "fixture"}], {}, {})
                global_store.finish_source("fixture", "collected", 1)
                item = {"checked_at": stamp, "records": []}
                audit_id = global_store.save_audit(item)
            selected_backend.cache_clear()
            before = file.read_bytes()
            self.assertEqual(apply_snapshot(file, adapter, 1)["opportunities"]["verified"], 1)
            self.assertTrue(all(row["inserted"] == 0 for row in apply_snapshot(file, adapter, 1).values()))
            self.assertEqual(before, file.read_bytes())
            self.assertEqual(sum(len(batch[3]) for batch in plans(file, 1)), 3)
            with patch.dict(os.environ, {"DATABASE_BACKEND": "postgresql", "DATABASE_URL": URL}):
                global_store.init_global()
                self.assertEqual(global_store.load_audit(audit_id), (audit_id, item))
                global_store.finish_source("fixture", "collected", 1)
                self.assertEqual(global_store.source_states()["fixture"]["recent_count"], 1)
                global_store.save_enrichment("digest", {"title": "한국어"})
                self.assertEqual(global_store.get_enrichment("digest"), {"title": "한국어"})
                adapter.record_daily({"started_at": stamp, "finished_at": stamp, "api_usage": {"cost_usd": "0.00"}})
                sqlite_store.save_rows([{"source": "postgres_fixture", "external_id": "1", "source_url": "https://example.test/1",
                                         "title": "수집", "organization": "fixture"}], {}, {})
                with closing(sqlite_store.connection()) as conn:
                    self.assertEqual(conn.execute("SELECT title FROM opportunities WHERE source = ?", ("postgres_fixture",)).fetchone()["title"], "수집")
            selected_backend.cache_clear()
            with adapter.raw() as conn:
                snapshots = conn.execute("SELECT parser_version FROM opportunity_inventory.raw_snapshots ORDER BY parser_version").fetchall()
                self.assertEqual(snapshots, [("legacy-sqlite",), ("opportunity-scrap-v1",)])
                self.assertEqual(conn.execute("SELECT count(*) FROM opportunity_inventory.daily_run_reports").fetchone()[0], 1)
                for script in ("api_preview.sql", "api_roles.sql", "api_global.sql"):
                    conn.execute((ROOT / "postgres" / script).read_text())
                inserts = """
                  INSERT INTO opportunity_api.catalog (source,external_id,scope,country,genres,lifecycle,deadline_at,title,
                    official_url,publication_status,review_status,is_verified,official_verified)
                  VALUES ('preview',%s,'international','JP',ARRAY['dance'],'open',now()+%s::interval,
                          '예시 작품','https://example.test',%s,%s,%s,true)
                  RETURNING id
                """
                published = conn.execute(inserts, ("public", "3 days", "published", "approved", True)).fetchone()[0]
                draft = conn.execute(inserts, ("draft", "3 days", "draft", "needs_review", False)).fetchone()[0]
                other = conn.execute(inserts, ("second", "21 days", "published", "approved", True)).fetchone()[0]
                conn.execute(inserts, ("ended", "-2 days", "published", "approved", True))
                conn.execute("""UPDATE opportunity_api.catalog
                    SET global_details = '{"city":"도쿄","unlisted_private":"discard this"}' WHERE id=%s""",(published,))
            reader = PostgreSQLAdapter(make_conninfo(URL, options="-crole=opportunity_api_reader"))
            admin = PostgreSQLAdapter(make_conninfo(URL, options="-crole=opportunity_api_reviewer"))
            with self.assertRaises(psycopg.errors.InsufficientPrivilege), reader.raw() as conn:
                conn.execute("SELECT * FROM opportunity_api.catalog")
            token = secrets.token_urlsafe(24)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler(reader, admin, token)) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_port}/v1"

                def get(path, method="GET", authorized=False):
                    headers = {"Authorization": f"Bearer {token}"} if authorized else {}
                    request = urllib.request.Request(base + path, headers=headers, method=method)
                    with urllib.request.urlopen(request, timeout=5) as response:
                        return json.load(response)

                try:
                    filtered = get("/opportunities?country=JP&genre=dance&q=%EC%98%88%EC%8B%9C")
                    self.assertEqual({str(published), str(other)}, {item["id"] for item in filtered["items"]})
                    page = get("/opportunities?limit=1")
                    next_page = get("/opportunities?" + urlencode({"limit": 1, "after": page["next_cursor"]}))
                    self.assertEqual({str(published), str(other)}, {page["items"][0]["id"], next_page["items"][0]["id"]})
                    self.assertIsNone(next_page["next_cursor"])
                    self.assertEqual(len(get("/opportunities/closing-soon")["items"]), 1)
                    global_items = get("/opportunities/global")["items"]
                    self.assertEqual({str(published), str(other)}, {item["id"] for item in global_items})
                    global_detail = get(f"/opportunities/global/{published}")
                    self.assertEqual(global_detail["details"], {"city": "도쿄"})
                    with self.assertRaises(urllib.error.HTTPError) as hidden_global:
                        get(f"/opportunities/global/{draft}")
                    self.assertEqual(hidden_global.exception.code, 404)
                    with self.assertRaises(urllib.error.HTTPError) as unauthorized:
                        get("/admin/opportunities/global-editorial")
                    self.assertEqual(unauthorized.exception.code,401)
                    self.assertEqual(get("/admin/opportunities/global-editorial",authorized=True)["records"],[])
                    with self.assertRaises(urllib.error.HTTPError) as unauth:
                        get("/admin/opportunities/pending")
                    self.assertEqual(unauth.exception.code, 401)
                    self.assertEqual(get(f"/admin/opportunities/{draft}/approve", "POST", True)["review_status"], "approved")
                    with self.assertRaises(urllib.error.HTTPError) as hidden:
                        get(f"/opportunities/{draft}")
                    self.assertEqual(hidden.exception.code, 404)
                    with concurrent.futures.ThreadPoolExecutor(6) as pool:
                        pages = list(pool.map(get, ["/opportunities"] * 12))
                    self.assertTrue(all(len(page["items"]) == 2 for page in pages))
                finally:
                    server.shutdown()
                    thread.join()

    def test_migration_rolls_back_earlier_table_when_later_row_conflicts(self):
        from core import global_store, sqlite_store
        adapter = PostgreSQLAdapter(URL)
        adapter.initialize()
        with adapter.raw() as conn:
            conn.execute("INSERT INTO opportunity_inventory.global_enrichments VALUES ('conflict-digest','{}') ON CONFLICT DO NOTHING")
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "conflict.sqlite"
            selected_backend.cache_clear()
            with patch.dict(os.environ, {"DATABASE_BACKEND": "sqlite"}), patch.object(sqlite_store, "SQLITE_PATH", file):
                global_store.init_global()
                sqlite_store.save_rows([{"source":"rollback_fixture","external_id":"1","title":"test",
                                         "organization":"fixture","source_url":"https://example.test/rollback"}], {}, {})
                global_store.save_enrichment("conflict-digest", {"changed": True})
            selected_backend.cache_clear()
            with self.assertRaisesRegex(ValueError, "Transaction rolled back"):
                apply_snapshot(file, adapter, 1)
        with adapter.raw() as conn:
            self.assertFalse(conn.execute("SELECT 1 FROM opportunity_inventory.opportunities WHERE source='rollback_fixture'").fetchone())

    def test_connection_failure_reaches_only_explicit_local_fallback(self):
        import psycopg
        selected_backend.cache_clear()
        with patch.dict(os.environ, {"DATABASE_BACKEND":"postgresql", "DATABASE_FALLBACK":"sqlite", "DATABASE_URL":URL}), patch(
            "core.inventory_adapter.PostgreSQLAdapter.raw", side_effect=psycopg.OperationalError("fixture outage"),
        ):
            self.assertEqual(selected_backend(), "sqlite")
        selected_backend.cache_clear()
