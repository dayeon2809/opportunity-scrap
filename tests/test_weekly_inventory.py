import json
import unittest
from copy import deepcopy

from core.weekly_inventory import verified_inventory_row


class VerifiedInventoryTest(unittest.TestCase):
    def setUp(self):
        identity = {"source": "museum", "external_id": "open-call"}
        self.row = {**identity, "source_url": "https://museum.example/news",
                    "normalized_json": json.dumps({**identity, "deadline": "old", "source_url": "https://museum.example/news",
                                                   "global_details": {"status": "closed", "eligibility": {}}})}
        self.payload = {**identity, "status": "open", "matching": {"korea_eligibility": "eligible", "eligibility_evidence": {"url": "https://museum.example/call", "quote": "Open worldwide"}}, "schedule_evidence": {},
                        "schedule": {"deadline_at": "2027-02-01T12:00:00+00:00"},
                        "official_url": "https://museum.example/call", "last_verified_date": "2026-12-24",
                        "application": {"status": "reachable", "url": "https://museum.example/apply"}}
        self.evidence = {**deepcopy(self.payload), "sources": [{"id": "museum", "external_id": "open-call", "url": self.row["source_url"]}], "source_url": self.row["source_url"],
                         "official": {"status": "verified", "url": self.payload["official_url"]}}

    def test_saved_fields_match_verified_record(self):
        row = verified_inventory_row(self.row, self.payload, self.evidence)
        self.assertEqual(row["deadline"], self.payload["schedule"]["deadline_at"])
        self.assertEqual(row["application_url"], self.payload["application"]["url"])
        self.assertEqual(row["original_publisher_url"], self.payload["official_url"])
        self.assertEqual(row["global_details"]["status"], "open")

    def test_merged_mismatched_records_are_held(self):
        for field, value in (("external_id", "other"), ("source", "other"),
                             ("application", {"status": "reachable", "url": "https://elsewhere.example/"}),
                             ("schedule", {"deadline_at": None}), ("source_url", "https://other.example/")):
            with self.subTest(field=field):
                self.assertIsNone(verified_inventory_row(self.row, self.payload, {**self.evidence, field: value}))

    def test_same_url_at_two_identities_is_held(self):
        self.evidence["sources"].append({**self.evidence["sources"][0], "external_id": "another-call"})
        self.assertIsNone(verified_inventory_row(self.row, self.payload, self.evidence))

    def test_closed_application_is_held(self):
        self.payload["application"]["status"] = "closed"
        self.assertIsNone(verified_inventory_row(self.row, self.payload, self.evidence))
