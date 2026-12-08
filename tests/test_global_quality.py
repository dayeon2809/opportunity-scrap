import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker

from core.global_audit import _revalidated_schedule, audit_rows, inspect_opportunity, summarize
from core.global_opportunity import normalize_global
from core.global_quality import MATCH_FIELDS, matching_fields
from core.global_reporting import active_summary, audit_changes, audit_events
from core.global_stage import export_audit, staging_batch, staging_plan
from core.global_store import init_global, load_audit, save_audit
from crawlers.public_http import CrawlError
from scripts.run_daily import daily
from test_global_pipeline import ENTRY, MemoryHTTP, raw

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
OFFICIAL = "https://example.com/calls/1"
APPLICATION = "https://example.com/forms/1"
CONFIG = {"official_sources": {}, "rules": {}}


def fixture():
    item = normalize_global(raw(), ENTRY, now=NOW)
    item.update(first_seen_at="2026-12-07T00:00:00+00:00", last_seen_at="2026-12-07T00:00:00+00:00")
    item["global_details"]["sources"] = [{"id": "host", "external_id": "1", "url": OFFICIAL}]
    return item


def inspect(pages, *, row=None, config=None):
    return inspect_opportunity(row or fixture(), ENTRY, config or CONFIG, MemoryHTTP(pages), NOW)


class GlobalQualityTests(unittest.TestCase):
    def test_grounded_work_fields_and_unconfirmed_currency(self):
        text = ("Eligible genres include dance, live performances and installations. "
                "Open to all nationalities. Companies may submit works. "
                "The proposed piece must be between 8-20 minutes. Maximum of 4 performers. "
                "Works must be ready to tour. The works must be a world premiere. "
                "The host will cover travel costs and will provide accommodation. "
                "Application fee: $25. The project grant is €1,000.")
        result = matching_fields(text, OFFICIAL)
        self.assertTrue(set(MATCH_FIELDS).issubset(result))
        self.assertIn("dance", result["eligible_genres"])
        self.assertIn("live_performance", result["work_format"])
        self.assertEqual(result["korea_eligibility"], "eligible")
        self.assertEqual(result["eligibility_evidence"]["url"], OFFICIAL)
        self.assertEqual(result["work_duration"], {"minimum": 8, "maximum": 20})
        self.assertEqual(result["performer_count"], {"minimum": None, "maximum": 4})
        self.assertEqual(result["premiere_requirement"], "premiere_required")
        self.assertTrue(result["touring_available"])
        self.assertTrue(result["travel_support"])
        self.assertTrue(result["accommodation_support"])
        self.assertEqual(result["funding_amount"]["currency"], "EUR")
        self.assertIsNone(result["airfare_support"])
        self.assertIsNone(result["application_fee"])
        self.assertEqual(matching_fields("An international festival.", OFFICIAL)["korea_eligibility"], "unknown")

    def test_curator_value_requires_fresh_same_document_evidence(self):
        rules = {"airfare_support": {"pattern": "Organizer pays round-trip airfare", "value": True}}
        self.assertIsNone(matching_fields("We welcome artists.", OFFICIAL, curated=rules)["airfare_support"])
        self.assertTrue(matching_fields("Organizer pays round-trip airfare.", OFFICIAL, curated=rules)["airfare_support"])

    def test_audit_detects_changed_deadline_and_closed_form(self):
        pages = {OFFICIAL: f"<h1>Festival Open Call 2027</h1><p>Open to all nationalities. Application deadline:"
                            f" 18 December 2026 20:30 CET.</p><a href='{APPLICATION}'>Apply now</a>",
                 APPLICATION: "<html><title>Apply</title>This form is no longer accepting responses.</html>"}
        audited = inspect(pages)
        self.assertEqual(audited["official"]["status"], "verified")
        self.assertEqual(audited["application"]["status"], "closed")
        self.assertEqual(audited["schedule"]["deadline_kst"], "2026-12-19T04:30:00+09:00")
        self.assertEqual(audited["status"], "unknown")

    def test_unreachable_official_page_never_inherits_active_fields(self):
        audited = inspect({OFFICIAL: CrawlError("HTTP 403 from example.com")})
        self.assertEqual(audited["official"]["status"], "restricted")
        self.assertIsNone(audited["schedule"])
        self.assertEqual(audited["status"], "unknown")
        self.assertEqual(audited["matching"]["korea_eligibility"], "unknown")

    def test_exact_end_of_day_requires_literal_boundary(self):
        detail = fixture()["global_details"]
        page = {"text": "Submit by the end of 8 December 2026 (midnight CET)."}
        rule = {"schedule": {"deadline_date": {
            "pattern": r"end of 8 December 2026 \(midnight CET\)", "value": "2026-12-08",
            "time": None, "timezone": "CET", "boundary": "end_of_day",
        }}}
        schedule, status, _ = _revalidated_schedule(detail, page, rule, NOW)
        self.assertEqual(status, "closing_soon")
        self.assertEqual(schedule["deadline_at"], "2026-12-09T00:00:00+01:00")
        self.assertIsNone(schedule["deadline_time"])

    def test_audit_groups_records_and_persists_local_snapshots(self):
        with tempfile.TemporaryDirectory() as folder, patch("core.sqlite_store.SQLITE_PATH", Path(folder) / "test.sqlite"):
            init_global()
            row = fixture()
            with patch("core.global_audit.PublicHTTP") as client, patch("core.global_audit.review_config", return_value=CONFIG):
                client.return_value.get.side_effect = CrawlError("HTTP 404")
                report = audit_rows([row, copy.deepcopy(row)], {"host": ENTRY}, now=NOW)
            self.assertEqual(report["summary"]["reviewed"], 1)
            audit_id = save_audit(report)
            self.assertEqual(load_audit(audit_id), (audit_id, report))

    def test_export_contract_and_staging_dry_run(self):
        pages = {OFFICIAL: "<h1>Festival Open Call 2027</h1><p>Open to all nationalities. "
                           "The application deadline is 18 December 2026 at 20:30 CET.</p>"}
        audited = inspect(pages)
        alternate = {**audited, "source": "directory", "external_id": "2"}
        records = [audited, alternate]
        export = export_audit({"checked_at": NOW.isoformat(), "records": records}, now=NOW)
        self.assertEqual(summarize(records)["reviewed"], 2)
        self.assertEqual(len(export["records"]), 1)
        schema = Path(__file__).resolve().parents[1] / "schemas/global-opportunities.v1.schema.json"
        Draft202012Validator(json.loads(schema.read_text()), format_checker=FormatChecker()).validate(export)
        self.assertEqual(staging_plan(export)["counts"], {"insert": 1})
        existing = staging_batch(export)
        self.assertEqual(staging_plan(export, existing=existing)["counts"], {"unchanged": 1})
        latest = {**export, "checked_at": "2026-12-09T12:00:00+00:00"}
        self.assertEqual(staging_plan(latest, existing=existing)["counts"], {"refresh": 1})
        collision = [{**existing[0], "external_id": "former-id"}]
        self.assertEqual(staging_plan(export, existing=collision)["counts"], {"conflict": 1})


    def test_official_locale_requires_current_evidence(self):
        config = {"official_sources": {}, "rules": {OFFICIAL: {"localization": {
            "pattern": "performance projects in Example City", "title_ko": "공연 공모",
            "summary_ko": "공연 작품을 모집합니다.", "city": "Example City",
        }}}}
        text = ("<h1>Festival Open Call 2027</h1><p>We seek performance projects in Example City. "
                "The application deadline is 18 December 2026 at 20:30 CET.</p>")
        a = inspect({OFFICIAL: text}, config=config)
        b = inspect({OFFICIAL: text.replace("Example City", "another city")}, config=config)
        self.assertEqual(a["title_ko"], "공연 공모")
        self.assertEqual(a["city"], "Example City")
        self.assertIsNone(b["title_ko"])
        first = {"checked_at": NOW.isoformat(), "records": [a]}
        second = {**first, "records": [b]}
        self.assertEqual(audit_changes(first, second)[0]["fields"], ["official_content"])
        self.assertEqual(audit_changes(second, {**first, "records": []})[0]["fields"], ["verification_lost"])

    def test_same_official_key_with_conflicting_closure_is_held(self):
        pages = {OFFICIAL: "<h1>Festival Open Call 2027</h1><p>Open to all nationalities. "
                           "The application deadline is 18 December 2026 at 20:30 CET.</p>"}
        active = inspect(pages)
        self.assertEqual(active["status"], "open")
        closed = {**active, "source": "directory", "external_id": "2", "status": "closed"}
        report = {"checked_at": NOW.isoformat(), "records": [closed, active]}
        self.assertFalse(export_audit(report, active_only=True, now=NOW)["records"])
        self.assertEqual(export_audit(report, now=NOW)["records"][0]["status"], "unknown")

    def test_economic_support_excludes_prizes_and_application_fees(self):
        empty = matching_fields("", OFFICIAL)
        fee = {"amount": "20", "currency": "EUR", "basis": "stated", "kind": "application_fee"}
        rows = [{"matching": {**empty, "application_fee": fee,
                              "funding_amount": {**fee, "kind": "prize"}},
                 "application": {"status": "unknown"}},
                {"matching": {**empty, "airfare_support": True,
                              "funding_amount": {**fee, "kind": "grant"}},
                 "application": {"status": "reachable"}}]
        self.assertEqual(active_summary(rows)["economic_support"], 1)


    def test_submission_portal_is_distinct_from_a_reachable_form(self):
        portal = "https://filmfreeway.com/ExampleFestival2027"
        pages = {OFFICIAL: f"<h1>Festival Open Call 2027</h1><p>Open to all nationalities. "
                           f"The deadline is 18 December 2026 at 20:30 CET.</p>"
                           f"<a href='{portal}'>Apply now</a>",
                 portal: "<html><title>Portal</title>Festival submission information.</html>"}
        self.assertEqual(inspect(pages)["application"], {"status": "portal_reachable", "url": portal})


    def test_daily_retries_failed_source_then_audits(self):
        failed = {"reports": [], "global": {"sources": [{"source": "host", "outcome": "failed"}]}}
        recovered = {"reports": [], "global": {"sources": [{"source": "host", "outcome": "collected"}]}}
        audit = {"checked_at": NOW.isoformat(), "summary": {"reviewed": 0}, "records": []}
        limits = SimpleNamespace(max_pages=1, limit=2, workers=1)
        with tempfile.TemporaryDirectory() as folder, patch("core.sqlite_store.SQLITE_PATH", Path(folder) / "test.sqlite"), patch(
            "scripts.run_daily.run_step", side_effect=[(1, failed), (0, recovered), (0, audit)],
        ) as step, patch("scripts.run_daily.source_states", return_value={"host": {"outcome": "collected"}}):
            report = daily(limits, Path(folder), NOW)
        self.assertTrue(report["ok"])
        self.assertEqual(report["failed_sources"], [])
        self.assertIn("--retry-failed", step.call_args_list[1].args)
        self.assertEqual(step.call_args_list[2].args[1], "audit")


    def test_secondary_official_proof_requires_current_link_evidence(self):
        guide = "https://example.com/calls/guide"
        config = {"official_sources": {}, "rules": {OFFICIAL: {"verification_documents": [{
            "url": guide, "connection_pattern": "current official guide",
            "eligibility": {"pattern": "Artists of every nationality are eligible", "value": "eligible"},
        }]}}}
        notice = ("<h1>Festival Open Call 2027</h1><p>See the current official guide. "
                  "Application deadline: 18 December 2026 20:30 CET. Submit a performance.</p>")
        page = "<h1>Application guidelines</h1><p>Artists of every nationality are eligible. Submit your application online.</p>"
        record = inspect({OFFICIAL: notice, guide: page}, config=config)
        self.assertEqual(record["matching"]["eligibility_evidence"]["url"], guide)
        self.assertEqual(record["quality"]["grade"], "B")
        self.assertIsNone(record["readiness"]["support"]["airfare"]["stated"])
        missing_link = inspect({OFFICIAL: notice.replace("current official guide", "festival news"), guide: page}, config=config)
        self.assertEqual(missing_link["matching"]["korea_eligibility"], "unknown")

    def test_application_login_required_and_daily_closed_count(self):
        login = "https://example.com/login"
        pages = {OFFICIAL: f"<h1>Festival Open Call 2027</h1><p>Open to all nationalities. "
                           f"The application deadline is 18 December 2026 at 20:30 CET.</p>"
                           f"<a href='{login}'>Apply now</a>",
                 login: "<html><title>Sign in</title>Account login required.</html>"}
        open_call = inspect(pages)
        self.assertEqual(open_call["application"]["restriction"], "login_required")
        a = {"checked_at": NOW.isoformat(), "records": [open_call]}
        b = {**a, "records": [{**open_call, "status": "closed"}]}
        report = audit_events(a, b, audit_changes(a, b))
        self.assertEqual(report["closed"], 1)
        self.assertEqual(report["cancelled"], 0)
        self.assertEqual(report["removed_http_410"], 0)


    def test_organizer_closure_overrides_future_deadline_and_aliases_share_identity(self):
        publisher = "https://example.com/news"
        config = {"official_sources": {}, "rules": {OFFICIAL: {
            "official_identity": "https://example.org/joint-call", "official_edition": "2027",
            "verification_documents": [{
                "url": publisher, "connection_pattern": "entry limit of 200",
                "closed_pattern": "Call is closed after reaching the entry limit",
            }],
        }}}
        pages = {OFFICIAL: "<h1>Festival Open Call 2027</h1><p>Application deadline is 18 December 2026 at 20:30 CET. "
                           "There is an entry limit of 200.</p>",
                 publisher: "<h1>Festival Open Call status</h1><p>Call is closed after reaching the entry limit. "
                            "Please watch for another opportunity.</p>"}
        closed = inspect(pages, config=config)
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(closed["quality"]["grade"], "D")
        self.assertEqual(closed["closure_evidence"]["url"], publisher)
        partner = {**closed, "source": "partner", "official": {"status": "verified", "url": "https://example.org/joint-call"}}
        report = {"checked_at": NOW.isoformat(), "records": [closed, partner]}
        self.assertEqual(len(export_audit(report)["records"]), 1)
        self.assertFalse(export_audit(report, active_only=True)["records"])


if __name__ == "__main__":
    unittest.main()
