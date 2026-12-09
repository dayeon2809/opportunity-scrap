"""Run single-session read benchmarks against a temporary synthetic table."""

import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.inventory_adapter import PostgreSQLAdapter

QUERIES = {
    "latest": "SELECT id FROM catalog_bench WHERE publication_status='published' AND review_status='approved' AND is_verified AND official_verified ORDER BY updated_at DESC, id DESC LIMIT 25",
    "closing": "SELECT id FROM catalog_bench WHERE publication_status='published' AND review_status='approved' AND is_verified AND official_verified AND deadline_at > now() AND deadline_at <= now()+interval '7 days' ORDER BY deadline_at,id LIMIT 25",
    "filters": "SELECT id FROM catalog_bench WHERE publication_status='published' AND korea_eligibility='eligible' AND scope='international' AND country='JP' AND economic_support AND genres @> ARRAY['dance'] AND application_units @> ARRAY['work'] LIMIT 25",
    "search": "SELECT id FROM catalog_bench WHERE publication_status='published' AND search @@ websearch_to_tsquery('simple','마감') LIMIT 25",
}


def index_plans(node):
    indexes = [node["Index Name"]] if "Index Name" in node else []
    for child in node.get("Plans", []):
        indexes.extend(index_plans(child))
    return indexes


def run():
    adapter = PostgreSQLAdapter(os.environ["DATABASE_URL"])
    results = {}
    with adapter.raw() as conn:
        conn.execute("CREATE TEMP TABLE catalog_bench (LIKE opportunity_api.catalog INCLUDING ALL) ON COMMIT DROP")
        for size in (1_000, 10_000, 100_000):
            conn.execute("TRUNCATE catalog_bench")
            conn.execute("""
              INSERT INTO catalog_bench(source,external_id,scope,country,genres,application_units,
                korea_eligibility,economic_support,lifecycle,deadline_at,title,official_url,
                publication_status,review_status,is_verified,official_verified,updated_at)
              SELECT 'fixture', n::text,
                case when mod(n,11)=0 then 'domestic' else 'international' end,
                (array['JP','AU','TH','CA','BR','NZ','KR'])[1+mod(n,7)],
                case when mod(n,13)=0 then array['dance'] else array['visual_arts'] end,
                case when mod(n,5)=0 then array['work'] else array['individual'] end,
                case when mod(n,4)=0 then 'eligible' else 'unknown' end, mod(n,9)<4, 'open',
                now() + (mod(n,90)+1)*interval '1 day',
                case when mod(n,75)=0 then '합성 마감' else 'Synthetic fixture' end,
                'https://example.test', 'published','approved',true,true,now()-n*interval '1 minute'
              FROM generate_series(1,%s) AS number(n)
            """, (size,))
            conn.execute("ANALYZE catalog_bench")
            measured = {}
            for name, query in QUERIES.items():
                plans = [conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]
                         for _ in range(8)]
                measured[name] = {"median_ms": round(statistics.median(p["Execution Time"] for p in plans[1:]), 3),
                                  "indexes": index_plans(plans[-1]["Plan"])}
            results[size] = measured
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
