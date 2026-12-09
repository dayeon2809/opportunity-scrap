"""Loopback-only prototype for the POPOK opportunity API contract."""

import argparse
import hmac
import json
import os
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.inventory_adapter import PostgreSQLAdapter
from core.global_editorial import editorial_records
from core.data_center import Busy, DataCenter, ExportLimited, SECTIONS

PUBLIC = "id, scope, country, genres, application_units, korea_eligibility, economic_support, deadline_at, deadline_local_date, title, summary, official_url, updated_at"
FACETS = {"scope": "scope", "country": "country", "korea_eligibility": "korea_eligibility",
          "economic_support": "economic_support", "genre": "genres", "unit": "application_units"}


def listing(conn, args, *, closing=False, international=False):
    predicates, bind = [], []
    for param, column in FACETS.items():
        if param not in args:
            continue
        value = args[param][0]
        if param == "economic_support":
            if value not in {"true", "false"}:
                raise ValueError("economic_support must be true or false")
            value = value == "true"
        predicates.append(f"{column} @> ARRAY[%s]" if param in {"genre", "unit"} else f"{column} = %s")
        bind.append(value)
    if "q" in args:
        predicates.append("search @@ websearch_to_tsquery('simple', %s)")
        bind.append(args["q"][0][:100])
    column, direction, comparator = ("deadline_at", "ASC", ">") if closing else ("updated_at", "DESC", "<")
    if closing:
        predicates.append("deadline_at <= now() + interval '7 days'")
    if "after" in args:
        stamp, opaque_id = args["after"][0].split(",", 1)
        value = datetime.fromisoformat(stamp)
        if value.tzinfo is None:
            raise ValueError("Cursor timestamp must contain a time zone")
        predicates.append(f"({column}, id) {comparator} (%s,%s)")
        bind.extend([value, UUID(opaque_id)])
    limit = int(args.get("limit", ["25"])[0])
    if not 1 <= limit <= 100:
        raise ValueError("limit must be 1 through 100")
    where = f" WHERE {' AND '.join(predicates)}" if predicates else ""
    columns, view = (PUBLIC + ', details', 'public_global_active') if international else (PUBLIC, 'public_active')
    rows = conn.execute(f"SELECT {columns} FROM opportunity_api.{view}{where} "
                        f"ORDER BY {column} {direction}, id {direction} LIMIT %s", (*bind, limit + 1)).fetchall()
    page = rows[:limit]
    cursor = f"{page[-1][column].isoformat()},{page[-1]['id']}" if len(rows) > limit else None
    return {"items": page, "next_cursor": cursor}


def handler(reader, admin, token, data_center=None):
    from psycopg import Error
    from psycopg.rows import dict_row

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status, payload):
            body = json.dumps(payload, default=str, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

        def authorized(self):
            supplied = self.headers.get("Authorization", "")
            return bool(token and admin and hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()))

        def do_GET(self):
            try:
                url = urlsplit(self.path)
                args = parse_qs(url.query, max_num_fields=12)
                if url.path.startswith("/v1/data-center/"):
                    if not data_center or not data_center.authorized(self.headers.get("Authorization", "")):
                        return self.send_json(401, {"error": "unauthorized"})
                    section = url.path.removeprefix("/v1/data-center/")
                    if section not in SECTIONS:
                        return self.send_json(404, {"error": "not_found"})
                    try:
                        return self.send_json(200, data_center.read(section, args))
                    except ExportLimited:
                        return self.send_json(429, {"error": "export_rate_limited"})
                    except Busy:
                        return self.send_json(503, {"error": "pool_busy"})
                is_admin = url.path.startswith("/v1/admin/")
                if is_admin and not self.authorized():
                    return self.send_json(401, {"error": "unauthorized"})
                with (admin if is_admin else reader).raw() as conn:
                    conn.row_factory = dict_row
                    if url.path == "/v1/admin/opportunities/global-editorial":
                        snapshot = conn.execute("SELECT report_json FROM opportunity_api.latest_global_audit").fetchone()
                        if not snapshot:
                            return self.send_json(200, {"schema_version": 1, "records": []})
                        statuses = conn.execute("""
                            SELECT id, official_key, publication_status, review_status, is_verified
                            FROM opportunity_api.catalog WHERE official_key IS NOT NULL
                        """).fetchall()
                        return self.send_json(200, editorial_records(snapshot["report_json"], {r["official_key"]: r for r in statuses}))
                    if url.path == "/v1/opportunities/global":
                        return self.send_json(200, listing(conn,args,international=True))
                    if url.path.startswith("/v1/opportunities/global/"):
                        id_value = UUID(url.path.rsplit("/", 1)[-1])
                        row = conn.execute(f"SELECT {PUBLIC}, details FROM opportunity_api.public_global_active WHERE id = %s", (id_value,)).fetchone()
                        return self.send_json(200,row) if row else self.send_json(404,{"error":"not_found"})
                    if url.path == "/v1/opportunities":
                        return self.send_json(200, listing(conn, args))
                    if url.path == "/v1/opportunities/closing-soon":
                        return self.send_json(200, listing(conn, args, closing=True))
                    if url.path == "/v1/opportunities/countries":
                        query = "SELECT country, count(*) FROM opportunity_api.public_active WHERE country IS NOT NULL GROUP BY country ORDER BY country"
                    elif url.path == "/v1/opportunities/genres":
                        query = "SELECT genre, count(*) FROM opportunity_api.public_active CROSS JOIN LATERAL unnest(genres) genre GROUP BY genre ORDER BY genre"
                    elif url.path == "/v1/opportunities/statistics":
                        query = "SELECT scope, count(*) FROM opportunity_api.public_active GROUP BY scope ORDER BY scope"
                    elif url.path == "/v1/admin/opportunities/pending":
                        query = "SELECT id, title, updated_at FROM opportunity_api.catalog WHERE review_status = 'needs_review' ORDER BY updated_at DESC, id DESC LIMIT 100"
                    elif url.path == "/v1/admin/crawl-runs":
                        query = "SELECT source, last_run_at, outcome FROM opportunity_inventory.global_source_runs ORDER BY last_run_at DESC LIMIT 100"
                    elif url.path.startswith("/v1/opportunities/"):
                        try:
                            id_value = UUID(url.path.rsplit("/", 1)[-1])
                        except ValueError:
                            return self.send_json(404, {"error": "not_found"})
                        row = conn.execute(f"SELECT {PUBLIC} FROM opportunity_api.public_active WHERE id = %s",
                                           (id_value,)).fetchone()
                        return self.send_json(200, row) if row else self.send_json(404, {"error": "not_found"})
                    else:
                        return self.send_json(404, {"error": "not_found"})
                    return self.send_json(200, {"items": conn.execute(query).fetchall()})
            except ValueError:
                self.send_json(400, {"error": "invalid_query"})
            except Error:
                self.send_json(503, {"error": "inventory_unavailable"})

        def do_POST(self):
            if not self.authorized():
                return self.send_json(401, {"error": "unauthorized"})
            match = re.fullmatch(r"/v1/admin/opportunities/([a-fA-F0-9-]+)/(approve|reject)", self.path)
            if not match:
                return self.send_json(404, {"error": "not_found"})
            try:
                id_value = UUID(match[1])
                decision = "approved" if match[2] == "approve" else "rejected"
                with admin.raw() as conn:
                    row = conn.execute("""
                        UPDATE opportunity_api.catalog SET review_status = %s, updated_at = now()
                        WHERE id = %s AND publication_status = 'draft' AND review_status = 'needs_review'
                        RETURNING review_status
                    """, (decision, id_value)).fetchone()
                if row:
                    return self.send_json(200, {"review_status": row[0]})
                return self.send_json(409, {"error": "review_conflict"})
            except ValueError:
                self.send_json(404, {"error": "not_found"})
            except Error:
                self.send_json(503, {"error": "inventory_unavailable"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=58137)
    args = parser.parse_args()
    reader = PostgreSQLAdapter(os.getenv("DATABASE_URL"))
    admin_dsn = os.getenv("PREVIEW_ADMIN_DATABASE_URL")
    admin = PostgreSQLAdapter(admin_dsn) if admin_dsn else None
    data_dsn = os.getenv("DATA_CENTER_DATABASE_URL")
    data_token = os.getenv("DATA_CENTER_READ_TOKEN")
    if data_token and data_token == os.getenv("PREVIEW_ADMIN_TOKEN"):
        parser.error("Data Center and editorial admin must use distinct tokens")
    data_center = DataCenter(data_dsn, data_token, os.getenv("DATA_CENTER_ENVIRONMENT")) if data_dsn else None
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler(reader, admin, os.getenv("PREVIEW_ADMIN_TOKEN"), data_center)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
