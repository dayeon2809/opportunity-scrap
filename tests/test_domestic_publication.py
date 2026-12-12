from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.check_domestic import plan
from scripts import update_opportunities


class DomesticPublicationTests(TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.row = {
            "id": "fixture", "source": "artnuri", "external_id": "a", "title": "Test", "organization": "Office",
            "normalized_title": "test", "normalized_organization": "office", "region": "서울",
            "source_url": "https://example.org/1", "application_url": "https://example.org/2",
            "opportunity_type": "call", "art_genres": ["music"], "lifecycle_status": "open",
            "application_start_at": self.now, "deadline": self.now + timedelta(days=2),
            "publication_status": "draft", "review_status": "approved", "is_verified": True,
        }

    def test_existing_verification_required(self):
        self.assertEqual(plan([self.row], self.now)[0], [self.row])
        for changes in ({"review_status": "rejected"}, {"is_verified": False},
                        {"review_status": "needs_review"}, {"deadline": self.now}, {"publication_status": "hidden"}):
            with self.subTest(changes=changes):
                self.assertFalse(plan([{**self.row, **changes}], self.now)[0])

    def test_ambiguous_drafts_and_published_duplicates_hold(self):
        for status in ["draft", "published"]:
            other = {**self.row, "id": "other", "publication_status": status}
            self.assertFalse(plan([self.row, other], self.now)[0])


class CollectionReportTests(TestCase):
    def test_global_report_default_and_explicit_atomic_output(self):
        with TemporaryDirectory() as directory, patch.object(update_opportunities, "ROOT", Path(directory)):
            first = update_opportunities.save_report({"global": {}}, "{}", None)
            self.assertEqual(first.parent, Path(directory) / "reports")
            self.assertEqual(first.read_text(), "{}\n")
            self.assertNotEqual(first, update_opportunities.save_report({"global": {}}, "{}", None))
            output = Path(directory) / "custom.json"
            output.write_text("old")
            update_opportunities.save_report({}, "{}", output)
            self.assertEqual(output.read_text(), "{}\n")
            self.assertIsNone(update_opportunities.save_report({}, "{}", None))
