import unittest
from datetime import datetime
from core.global_dates import extract_schedule, lifecycle
from core.validate import domestic_status

NOW = datetime.fromisoformat("2026-12-17T10:00:00+09:00")


class ApplicationLifecycleTest(unittest.TestCase):
    def test_domestic_kst_boundary_and_extension(self):
        row = {"deadline": "2026-12-17T10:00:00"}
        self.assertEqual(domestic_status(row, NOW), "closed")
        row["deadline"] = "2026-12-17T10:01:00"
        self.assertEqual(domestic_status(row, NOW), "open")
        row["title"] = "모집 취소"
        self.assertEqual(domestic_status(row, NOW), "cancelled")

    def test_rolling_and_unspecified(self):
        self.assertEqual(domestic_status({"raw_data":{"period_text":"연중 상시모집"}}, NOW), "rolling")
        self.assertEqual(domestic_status({"published_at":"2026-12-25"}, NOW), "unknown")

    def test_explicit_midnights(self):
        for clock, expected in [("00:00","closed"), ("24:00","closing_soon"), ("midnight","unknown")]:
            with self.subTest(clock=clock):
                schedule, _ = extract_schedule("Application deadline: December 17, 2026 " + clock + " JST")
                self.assertEqual(lifecycle(schedule, now=NOW), expected)

    def test_event_date_is_not_a_deadline(self):
        schedule,_ = extract_schedule("Application deadline pending. Festival ends December 21, 2026.")
        self.assertNotIn("deadline_date", schedule)
