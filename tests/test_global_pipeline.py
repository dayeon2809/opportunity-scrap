import tempfile
import unittest
from argparse import Namespace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from core.global_dates import deadline_instant, extract_schedule, lifecycle
from core.global_dedupe import representatives
from core.global_enrich import EnrichmentError, OpenAIEnricher, SCHEMA, check_output
from core.global_opportunity import korea_status, normalize_global, refresh_status
from core.global_pipeline import run_global
from core.global_store import init_global, source_states, stored_global
from core.supabase_sync import _comparable, sync_rows
from crawlers.global_sources import crawl
from crawlers.public_http import CrawlError, Document, PublicHTTP, public_url

NOW = datetime(2026, 12, 7, 11, tzinfo=timezone.utc)
ENTRY = {"id": "host", "name": "Art Center", "url": "https://example.com/open",
         "method": "html_list", "detail_path": r"^/calls/[^/]+$", "enabled": True, "verification": "collected"}
SOURCE_TEXT = (
    "Applications are welcomed from artists of any nationality. Artists may submit completed works. "
    "The host provides accommodation. Airfare will be reimbursed. Application deadline: 18 December 2026 at 18:30 CET."
)


def raw(**values):
    return {
        "source": "host", "external_id": "1", "title": "Festival Open Call 2027", "listing_title": "Festival Open Call 2027",
        "text": SOURCE_TEXT, "source_url": "https://example.com/calls/1", "official_url": "https://example.com/calls/1",
        "application_url": "https://example.com/forms/1", "application_verified": True, "is_official_source": True,
        "thumbnail_url": None, "evidence_url": "https://example.com/calls/1", "organization": "Art Center",
        "country": "GB", "region": "Europe", "city": None, "language": "en", **values,
    }


class MemoryHTTP:
    def __init__(self, pages):
        self.pages = pages
        self.read = []

    def get(self, url):
        self.read.append(url)
        page = self.pages[url]
        if isinstance(page, Exception):
            raise page
        return Document(url, page.encode(), "text/html; charset=utf-8")


def empty_value(schema):
    if schema.get("type") == "object":
        return {k: empty_value(v) for k, v in schema["properties"].items()}
    if schema.get("type") == "array":
        return []
    return None


class GlobalPipelineTests(unittest.TestCase):
    def test_exact_deadline_and_dst(self):
        row = normalize_global(raw(), ENTRY, now=NOW)
        details = row["global_details"]
        self.assertEqual(details["schedule"]["deadline_kst"], "2026-12-19T02:30:00+09:00")
        self.assertEqual(details["eligibility"]["korea_status"], "eligible")
        self.assertIn("work", details["eligibility"]["applicant_types"])
        self.assertTrue(details["funding"]["airfare"])
        self.assertTrue(details["funding"]["accommodation"])
        self.assertTrue(refresh_status(row, datetime(2026, 12, 21, tzinfo=timezone.utc)))
        self.assertEqual(details["status"], "closed")
        self.assertIsNone(deadline_instant({"deadline_date": "2026-10-25", "deadline_time": "02:30:00",
                                            "deadline_timezone": "Europe/Paris"}))

    def test_date_only_and_language(self):
        for text in ("応募締切：2026年12月8日", "Bewerbungsfrist: 8. Dezember 2026",
                     "Convocatoria. Fecha límite: 8 de diciembre de 2026",
                     "Open Call 01 Nov - 8 December 2026"):
            with self.subTest(text=text):
                schedule, evidence = extract_schedule(text)
                self.assertEqual(schedule["deadline_date"], "2026-12-08")
                self.assertIsNone(schedule["deadline_time"])
                self.assertIsNone(deadline_instant(schedule))
                self.assertIn("2026", evidence["deadline_date"])
        self.assertIsNone(extract_schedule("Application deadline: November 9")[0].get("deadline_date"))
        exact, _ = extract_schedule("Application deadline: 2026-12-08T17:00:00+08:00")
        self.assertEqual(deadline_instant(exact).isoformat(), "2026-12-08T17:00:00+08:00")
        self.assertEqual(lifecycle({"deadline_date": "2026-12-07"}, now=NOW), "unknown")
        self.assertEqual(lifecycle({"deadline_date": "2026-12-01"}, now=NOW), "closed")
        self.assertEqual(lifecycle({"deadline_date": "2026-12-30", "application_start_date": "2026-12-20"}, now=NOW), "upcoming")
        self.assertEqual(lifecycle({"rolling": True}, now=NOW), "rolling")
        self.assertEqual(lifecycle({"rolling": True}, now=NOW, cancelled=True), "cancelled")

    def test_ambiguous_eligibility_and_no_false_funding(self):
        self.assertEqual(korea_status("International Arts Residency, December 2026", {}, {}), ("unknown", None))
        restricted = "Open only to Canadian citizens."
        self.assertEqual(korea_status(restricted, {}, {})[0], "ineligible")
        self.assertEqual(korea_status("Applicants must be based in Japan.", {}, {})[0], "conditional")
        self.assertEqual(korea_status("Open to all nationalities except for Korean nationals.", {}, {})[0], "ineligible")
        row = normalize_global(raw(text="The residency fee includes accommodation. Airfare will not be covered."), ENTRY, now=NOW)
        funding = row["global_details"]["funding"]
        self.assertIsNone(funding["accommodation"])
        self.assertFalse(funding["airfare"])

    def test_schema_validation_and_factual_grounding(self):
        payload = empty_value(SCHEMA)
        payload["title_ko"] = "예술 공모"
        payload["funding"]["grant_amount"] = {"value": 350, "quote": "Grant is €500."}
        payload["funding"]["grant_currency"] = {"value": "EUR", "quote": "Grant is €500."}
        payload["schedule"]["deadline_date"] = {"value": "2026-12-23", "quote": "Deadline: December 18, 2026"}
        result = check_output(payload, "Grant is €500. Deadline: December 18, 2026")
        self.assertEqual(result["title_ko"], "예술 공모")
        self.assertNotIn("grant_amount", result["funding"])
        self.assertEqual(result["funding"]["grant_currency"], "EUR")
        self.assertNotIn("deadline_date", result["schedule"])
        payload.pop("title_ko")
        with self.assertRaises(EnrichmentError):
            check_output(payload, SOURCE_TEXT)

    def test_optional_model_transport_and_refusal(self):
        import json
        payload = empty_value(SCHEMA)
        payload["title_ko"] = "작품 공모"
        with patch("core.global_enrich.OPENAI_API_KEY", "test-key"), patch("core.global_enrich.requests.post") as post:
            response = post.return_value
            response.ok = True
            response.json.return_value = {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "output_text", "text": json.dumps(payload)}]},
            ]}
            self.assertEqual(OpenAIEnricher()(raw())["title_ko"], "작품 공모")
            self.assertTrue(post.call_args.kwargs["json"]["text"]["format"]["strict"])
            response.json.return_value = {"status": "completed", "output": [
                {"type": "message", "content": [{"type": "refusal", "refusal": "unavailable"}]},
            ]}
            with self.assertRaises(EnrichmentError):
                OpenAIEnricher()(raw())

    def test_merge_prefers_organizer_without_changing_identity(self):
        syndicated = normalize_global(raw(source="syndicated", is_official_source=False,
                                           source_url="https://directory.example.org/calls/1"), ENTRY, now=NOW)
        official = normalize_global(raw(official_url="https://example.com/calls/1.pdf",
                                        official_aliases=["https://example.com/calls/1"]), ENTRY, now=NOW)
        later_round = normalize_global(raw(title="Festival Open Call 2028", external_id="2"), ENTRY, now=NOW)
        rows = [
            {**syndicated, "first_seen_at": "a", "last_seen_at": "a"},
            {**official, "first_seen_at": "b", "last_seen_at": "b"},
            {**later_round, "first_seen_at": "c", "last_seen_at": "c"},
        ]
        merged = representatives(rows)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["source"], "syndicated")
        self.assertEqual(merged[0]["source_url"], official["source_url"])
        self.assertEqual(len(merged[0]["global_details"]["sources"]), 2)

    def test_crawl_paginates_and_distinguishes_failures_from_empty(self):
        http = MemoryHTTP({
            ENTRY["url"]: '<a href="/calls/1">Call for works</a><a rel="next" href="?page=2">Next</a>',
            ENTRY["url"] + "?page=2": '<a href="/calls/2">Call for artists</a>',
            "https://example.com/calls/1": f'<main><h1>Call for works</h1><p>{SOURCE_TEXT}</p><a href="/forms/1">Apply now</a></main>',
            "https://example.com/calls/2": CrawlError("HTTP 503"),
            "https://example.com/forms/1": "<h1>Form</h1>",
        })
        result = crawl(ENTRY, http, 2, 2)
        self.assertEqual(result.discovered, 2)
        self.assertTrue(result.records[0]["application_verified"])
        self.assertEqual(result.errors[0]["stage"], "detail")
        self.assertFalse(result.empty_confirmed)
        self.assertTrue(crawl(ENTRY, MemoryHTTP({ENTRY["url"]: "<p>There are currently no open calls</p>"}), 1, 2).empty_confirmed)
        with self.assertRaisesRegex(CrawlError, "zero items"):
            crawl(ENTRY, MemoryHTTP({ENTRY["url"]: "<p>New page layout</p>"}), 1, 2)

    def test_public_fetch_respects_robots_wildcards_and_private_destinations(self):
        http = PublicHTTP(0)
        self.addCleanup(http.close)
        url = "https://example.com/private/report?x=1"
        with patch.object(http, "_request") as request, patch("crawlers.public_http.socket.getaddrinfo") as dns:
            dns.return_value = [(2, 1, 6, "", ("93.184.215.14", 0))]
            response = request.return_value.__enter__.return_value
            response.is_redirect = False
            response.status_code = 200
            response.headers = {"Content-Type": "text/plain"}
            response.iter_content.return_value = iter([b"User-agent: *\nDisallow: /private/*\n"])
            with self.assertRaisesRegex(CrawlError, "robots.txt disallows"):
                http.get(url)
            self.assertEqual(request.call_count, 1)
            dns.return_value = [(2, 1, 6, "", ("127.0.0.1", 0))]
            with self.assertRaisesRegex(CrawlError, "non-public"):
                http.get("https://other.example.com/report")
            self.assertEqual(request.call_count, 1)
        self.assertIsNone(public_url("", ENTRY["url"]))

    def test_retry_backoff_and_host_cooldown(self):
        from unittest.mock import Mock
        client = Mock()
        limited = Mock(status_code=429, headers={"Retry-After": "0"})
        healthy = Mock(status_code=200, headers={})
        client.get.side_effect = [limited, healthy]
        http = PublicHTTP(0, client=client)
        with patch("crawlers.public_http.time.sleep") as sleep:
            self.assertIs(http._request("https://example.com/call", 0), healthy)
        limited.close.assert_called_once()
        self.assertEqual(client.get.call_count, 2)
        self.assertIn(1, [call.args[0] for call in sleep.call_args_list])
        client.get.side_effect = None
        client.get.return_value = Mock(status_code=429, headers={"Retry-After": "120"})
        self.assertEqual(http._request("https://example.com/next", 0).status_code, 429)
        with self.assertRaisesRegex(CrawlError, "rate limited"):
            http._request("https://example.com/another", 0)

    def test_pipeline_keeps_sqlite_cache_and_isolates_source_failures(self):
        from crawlers.global_sources import CrawlResult
        from core.global_enrich import input_hash
        from core.global_store import save_enrichment

        args = Namespace(delay=1, max_pages=1, limit=2, workers=2, apply=False, enrich=False,
                         status_only=False, enrichment_limit=5)
        other = {**ENTRY, "id": "error"}
        with tempfile.TemporaryDirectory() as directory, patch("core.sqlite_store.SQLITE_PATH", Path(directory) / "test.sqlite"):
            init_global()
            save_enrichment(input_hash(raw()), {"title_ko": "페스티벌 작품 공모"})
            with patch("core.global_pipeline._crawl", side_effect=[
                (ENTRY, CrawlResult([raw()], discovered=1), None),
                (other, None, "HTTP 503"),
            ]):
                report = run_global([ENTRY, other], {"host": ENTRY, "error": other}, args)
            self.assertEqual(report["enrichment"]["cached"], 1)
            self.assertEqual(len(report["sources"]), 2)
            for outcome in report["sources"]:
                for metric in ("fetch_ms", "thread_cpu_ms"):
                    self.assertGreaterEqual(outcome[metric], 0)
            stored = stored_global(["host"])
            self.assertEqual(stored[0]["title"], "페스티벌 작품 공모")
            self.assertEqual(source_states()["error"]["consecutive_failures"], 1)
            self.assertEqual(source_states()["host"]["outcome"], "collected")

    def test_supabase_legacy_writer_rejects_global_records_and_compares_exact_dates(self):
        row = normalize_global(raw(), ENTRY, now=NOW)
        with self.assertRaisesRegex(ValueError, "staging"):
            sync_rows([row], dry_run=False)
        self.assertEqual(_comparable("deadline", "2026-12-19T02:30:00+09:00"),
                         _comparable("deadline", "2026-12-18T17:30:00Z"))


if __name__ == "__main__":
    unittest.main()
