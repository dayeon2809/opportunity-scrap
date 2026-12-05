import unittest
from datetime import datetime, timezone

from core.dedupe import dedupe_run, probable_duplicate
from core.normalize import canonicalize_url, compute_lifecycle_status, normalize_opportunity, normalize_title
from core.validate import validate_opportunity
from crawlers.artnuri import parse_dates


class PipelineTests(unittest.TestCase):
    def test_title_and_url_normalization(self):
        self.assertEqual(normalize_title("[공고] 2026년도 무용 지원 사업"), "무용지원사업")
        self.assertEqual(canonicalize_url("https://www.EXAMPLE.com/a/?utm_source=x&b=2"), "https://example.com/a?b=2")

    def test_artnuri_dates(self):
        self.assertEqual(parse_dates("2026. 8. 1 ~ 2026. 8. 31 18:00"), ["2026-08-01T23:59:00+09:00", "2026-08-31T18:00:00+09:00"])

    def test_run_dedupe_and_cross_source_candidate(self):
        base = normalize_opportunity({"source": "artnuri", "external_id": "1", "title": "청년예술 지원사업", "organization": "한국문화재단", "source_url": "https://example.com/1", "application_url": "https://apply.example.com/1", "application_start_at": "2026-08-01T00:00:00+09:00", "deadline": "2026-08-31T23:59:00+09:00", "art_genres": ["dance"]})
        other = normalize_opportunity({**base, "source": "manual", "external_id": "2", "source_url": "https://other.example.com/2", "canonical_source_url": ""})
        self.assertEqual(len(dedupe_run([base, base])), 1)
        self.assertTrue(probable_duplicate(base, other))

    def test_validation_holds_missing_application_url(self):
        row = normalize_opportunity({"source": "artnuri", "external_id": "1", "title": "지원", "organization": "기관", "source_url": "https://example.com/1", "application_start_at": "2026-08-01T00:00:00+09:00", "deadline": "2026-08-31T23:59:00+09:00"})
        self.assertIn("invalid:application_url", validate_opportunity(row))

    def test_job_type_does_not_require_application_start_at(self):
        # 아트모아 등 채용 공고는 접수 시작일이 없는 경우가 많다(상시/즉시 접수) — 마감일만 있으면
        # 유효해야 한다. 2026-12 실데이터 점검에서 발견된 artmore 크롤러 수정과 짝을 이루는 테스트.
        row = normalize_opportunity({
            "source": "artmore", "external_id": "1", "title": "채용", "organization": "회사",
            "source_url": "https://example.com/1", "application_url": "https://example.com/1",
            "opportunity_type": "job", "deadline": "2026-12-23T23:59:00+09:00",
        })
        self.assertNotIn("invalid:application_start_at", validate_opportunity(row))
        self.assertNotIn("invalid:date_range", validate_opportunity(row))

    def test_grant_type_still_requires_application_start_at(self):
        row = normalize_opportunity({
            "source": "artnuri", "external_id": "2", "title": "지원사업", "organization": "기관",
            "source_url": "https://example.com/2", "application_url": "https://example.com/2",
            "opportunity_type": "grant", "deadline": "2026-12-23T23:59:00+09:00",
        })
        self.assertIn("invalid:application_start_at", validate_opportunity(row))

    def test_lifecycle_status_closed_when_deadline_passed(self):
        now = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.assertEqual(compute_lifecycle_status("2026-01-01T00:00:00+09:00", "2026-01-31T23:59:00+09:00", now=now), "closed")

    def test_lifecycle_status_open_when_within_range(self):
        now = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.assertEqual(compute_lifecycle_status("2026-11-01T00:00:00+09:00", "2026-12-31T23:59:00+09:00", now=now), "open")

    def test_lifecycle_status_upcoming_when_not_started(self):
        now = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.assertEqual(compute_lifecycle_status("2027-01-01T00:00:00+09:00", "2027-01-31T23:59:00+09:00", now=now), "upcoming")

    def test_lifecycle_status_undated_without_deadline(self):
        self.assertEqual(compute_lifecycle_status(None, None), "undated")

    def test_normalize_opportunity_sets_lifecycle_status(self):
        row = normalize_opportunity({"source": "artnuri", "external_id": "9", "title": "지원", "organization": "기관", "source_url": "https://example.com/9", "application_url": "https://apply.example.com/9", "deadline": "2000-01-01T00:00:00+09:00"})
        self.assertEqual(row["lifecycle_status"], "closed")

    def test_lifecycle_status_date_only_deadline_means_end_of_day_kst_not_midnight_utc(self):
        # 실제 버그(2026-12-05 수정): 마감일이 "2026-12-21"처럼 날짜만 있으면 예전 코드는
        # 이를 UTC 자정으로 간주해 한국시간 오전 9시에 이미 마감된 것으로 잘못 판정했다.
        # 마감일 당일 한국시간 낮(예: 오후 3시)에는 아직 "open"이어야 한다.
        now_deadline_afternoon_kst = datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc)  # = 2026-12-21 15:00 KST
        self.assertEqual(compute_lifecycle_status("2026-12-01T00:00:00+09:00", "2026-12-21", now=now_deadline_afternoon_kst), "open")

        # 마감일 다음날 한국시간 자정 직후에는 확실히 closed여야 한다.
        now_next_day_kst = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)  # = 2026-12-22 00:00 KST
        self.assertEqual(compute_lifecycle_status("2026-12-01T00:00:00+09:00", "2026-12-21", now=now_next_day_kst), "closed")

    def test_lifecycle_status_date_only_application_start_is_not_shifted_to_end_of_day(self):
        # 시작일에는 "그날 23:59까지 밀기" 보정을 적용하면 안 된다 — 마감일에만 해당하는 보정.
        now_start_day_morning_kst = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)  # = 2026-12-01 08:00 KST
        self.assertEqual(compute_lifecycle_status("2026-12-01", "2026-12-31", now=now_start_day_morning_kst), "open")


if __name__ == "__main__":
    unittest.main()

