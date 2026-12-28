"""Regression tests for verified weekly inventory promotion (no DB writes)."""
import copy
import json
import unittest
import os
import sqlite3
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

from core import weekly_inventory
from core.weekly_inventory import row_matches_verified_candidate


class WeeklyInventoryVerificationTest(unittest.TestCase):
    def setUp(self):
        schedule = {"deadline_at": "2027-02-01T00:00:00+00:00", "closed": False, "cancelled": False}
        detail = {
            "official_url": "https://example.org/call", "official_verified": True,
            "application_url": "https://example.org/apply", "application_verified": True,
            "status": "open", "schedule": schedule,
            "title_original": "Festival 2027", "organizer": "Festival", "country": "DE",
            "opportunity_type": "festival", "eligibility": {"korea_status": "eligible"},
            "last_verified_date": "2026-12-24",
        }
        self.row = {"source": "festival", "external_id": "2027", "title": "Festival 2027",
                    "organization": "Festival", "source_url": "https://example.org/call"}
        self.normalized = {**self.row, "global_details": detail, "deadline": schedule["deadline_at"],
                           "original_publisher_url": detail["official_url"], "canonical_source_url": detail["official_url"],
                           "application_url": detail["application_url"]}
        self.item = {"source": "festival", "external_id": "2027", "official_key": "key",
                     "payload": {"source": "festival", "external_id": "2027", "official_key": "key",
                                 "quality": {"official": "verified"}, "status": "open",
                                 "official_url": detail["official_url"],
                                 "application": {"url": detail["application_url"], "status": "reachable"},
                                 "title": "Festival 2027", "organizer": "Festival", "country": "DE",
                                 "type": "festival", "schedule": copy.deepcopy(schedule),
                                 "matching": {"korea_eligibility": "eligible", "eligibility_evidence": {"url": detail["official_url"], "quote": "Open worldwide"}}, "last_verified_date": "2026-12-24"}}

    def matches(self):
        return row_matches_verified_candidate({**self.row, "normalized_json": json.dumps(self.normalized)}, self.item)

    def test_matching_candidate(self):
        self.assertTrue(self.matches())

    def test_changed_official_url_holds_old_row(self):
        self.item["payload"]["official_url"] = "https://example.org/current"
        self.assertFalse(self.matches())

    def test_duplicate_winner_route_does_not_promote_incumbent(self):
        self.item["payload"]["application"]["url"] = "https://example.org/new-form"
        self.assertFalse(self.matches())

    def test_unverified_application_held(self):
        self.item["payload"]["application"]["status"] = "not_verifiable"
        self.assertFalse(self.matches())

    def test_unverified_local_application_held(self):
        self.normalized["global_details"]["application_verified"] = False
        self.assertFalse(self.matches())

    def test_changed_deadline_held(self):
        self.item["payload"]["schedule"]["deadline_at"] = "2027-03-01T00:00:00+00:00"
        self.assertFalse(self.matches())

    def test_old_top_level_deadline_held(self):
        self.normalized["deadline"] = "2027-01-01T00:00:00+00:00"
        self.assertFalse(self.matches())

    def test_wrong_identity_held(self):
        self.item["payload"]["external_id"] = "another"
        self.assertFalse(self.matches())

    def test_ineligible_held(self):
        self.item["payload"]["matching"]["korea_eligibility"] = "ineligible"
        self.assertFalse(self.matches())

    def test_uncertain_eligibility_or_missing_proof_held(self):
        for status in ("conditional", "unknown"):
            self.normalized["global_details"]["eligibility"]["korea_status"] = status
            self.item["payload"]["matching"]["korea_eligibility"] = status
            self.assertFalse(self.matches())
        self.normalized["global_details"]["eligibility"]["korea_status"] = "eligible"
        self.item["payload"]["matching"] = {"korea_eligibility": "eligible"}
        self.assertFalse(self.matches())

    def test_missing_detail_held(self):
        del self.normalized["global_details"]
        self.assertFalse(self.matches())

    def test_sync_rejects_mismatch_before_insert_and_is_idempotent(self):
        local = sqlite3.connect(":memory:")
        local.row_factory = sqlite3.Row
        local.execute("CREATE TABLE opportunities (source TEXT, external_id TEXT, title TEXT, organization TEXT, source_url TEXT, normalized_json TEXT, raw_json TEXT, validation_errors TEXT, first_seen_at TEXT, last_seen_at TEXT)")
        local.execute("INSERT INTO opportunities VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (*self.row.values(), json.dumps(self.normalized), "{}", "[]", "2026-12-24", "2026-12-24"))
        saved = []
        class Sink:
            def execute(self, sql, values=None):
                if "source_registry" in sql:
                    return [("festival",)]
                if sql.startswith("SELECT source,external_id"):
                    return saved
                if sql.startswith("INSERT INTO"):
                    saved.append((values[0], values[1], values[4], values[5]["global_details"]))
                return []
        sink = Sink()
        class LocalView:
            def execute(self, *args):
                return local.execute(*args)
            def close(self):
                pass
        psycopg_json = SimpleNamespace(Jsonb=lambda value: value)
        batch_module = SimpleNamespace(batches=lambda candidates, size: [("batch", candidates)])
        evidence = {**self.item["payload"], "official": {"status": "verified", "url": self.item["payload"]["official_url"]},
                    "source_url": self.row["source_url"], "sources": [{"id": "festival", "external_id": "2027", "url": self.row["source_url"]}]}
        self.item["payload"]["schedule_evidence"] = {}
        with patch.dict(sys.modules, {"psycopg.types.json": psycopg_json, "scripts.stage_global_batch": batch_module}), \
             patch.dict(os.environ, {"DATABASE_URL": "not-a-real-database"}), \
             patch.object(weekly_inventory, "SQLiteAdapter", return_value=SimpleNamespace(connect=lambda **kw: LocalView())), \
             patch.object(weekly_inventory, "PostgreSQLAdapter", return_value=SimpleNamespace(raw=lambda: nullcontext(sink))), \
             patch.object(weekly_inventory, "stored_global", return_value=[]), \
             patch.object(weekly_inventory, "audit_rows", return_value={"records": [evidence]}), \
             patch.object(weekly_inventory, "save_audit"), \
             patch.object(weekly_inventory, "export_audit"), \
             patch.object(weekly_inventory, "staging_batch", return_value=[self.item]):
            outcomes = [{"source": "festival", "outcome": "collected"}]
            self.item["payload"]["official_url"] = "https://example.org/new-call"
            result = weekly_inventory.sync_weekly_inventory(outcomes, {})
            self.assertEqual(result["inserted"], 0)
            self.assertEqual(result["held_mismatch"], 1)
            self.assertEqual(saved, [])
            self.item["payload"]["official_url"] = "https://example.org/call"
            # A matching payload with conflicting source evidence must count as
            # one hold, even though it passes the first comparison.
            with patch.dict(evidence, {"sources": []}):
                conflict = weekly_inventory.sync_weekly_inventory(outcomes, {})
                self.assertEqual(conflict["held_mismatch"], 1)
                self.assertEqual(conflict["held"], 1)
                self.assertEqual(conflict["verified"], conflict["inserted"] + conflict["preserved"] + conflict["held"])
                self.assertEqual(saved, [])
            self.assertEqual(weekly_inventory.sync_weekly_inventory(outcomes, {})["inserted"], 1)
            self.assertEqual(weekly_inventory.sync_weekly_inventory(outcomes, {})["inserted"], 0)
            self.assertEqual(len(saved), 1)
        local.close()
