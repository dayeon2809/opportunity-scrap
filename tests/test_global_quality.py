import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from jsonschema import Draft202012Validator, FormatChecker

from core.global_audit import _revalidated_schedule, audit_rows, inspect_opportunity, summarize
from core.global_opportunity import normalize_global
from core.global_quality import MATCH_FIELDS, matching_fields
from core.global_stage import export_audit, staging_batch, staging_plan
from core.global_store import init_global, load_audit, save_audit
from crawlers.public_http import CrawlError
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


if __name__ == "__main__":
    unittest.main()
