from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from core.global_editorial import editorial_records


class GlobalEditorialTest(unittest.TestCase):
    @patch("core.global_editorial.export_audit")
    def test_verified_sources_stay_draft_and_record_version_tracks_facts(self, export):
        base = {"official_key": "key", "last_verified_date": "2026-12-08", "quality":{"official":"verified"},
                "schedule":{"deadline_date":"2027-01-01"}}
        export.return_value = {"checked_at":"2026-12-08T03:00:00+00:00","records":[base]}
        first = editorial_records({}, {})["records"][0]
        self.assertTrue(first["source_verified"])
        self.assertFalse(first["is_verified"])
        self.assertEqual(first["publication_status"],"draft")
        self.assertEqual(first["review_status"],"needs_review")
        base["last_verified_date"] = "2026-12-09"
        approved = editorial_records({}, {"key":{"id":"existing-id","publication_status":"published","review_status":"approved","is_verified":True}},
                                      now=datetime.now(timezone.utc))["records"][0]
        self.assertEqual(approved["record_version"],first["record_version"])
        self.assertEqual(approved["id"],"existing-id")
        base["schedule"]["deadline_date"] = "2027-01-02"
        self.assertNotEqual(editorial_records({}, {})["records"][0]["record_version"],first["record_version"])
