from datetime import datetime
import unittest
from unittest.mock import patch
from crawlers import artmore
from core.validate import domestic_status


def listing(key, label):
    return (f'<a class="jobs_title" href="/sub/recruit/search_view.do?rec_idx={key}">'
            f'<span class="jobs_list_state">{label}</span>작품 모집</a>')


class ArtmoreCollectionTest(unittest.TestCase):
    def test_closed_badge_beats_future_deadline_not_related_ads(self):
        for label, result in [("종료", "closed"), ("마감", "closed"), ("진행중", "open"), ("취소", "cancelled")]:
            with self.subTest(label=label):
                item = artmore.parse_list(listing(7, label))[0]
                html = '<table><tr><td data-tit="접수마감일">~ 2026-12-30</td></tr></table>' + listing(8, "종료")
                data = artmore.parse_detail(html, item)
                self.assertEqual(domestic_status(data, datetime.fromisoformat("2026-12-28T10:00:00+09:00")), result)

    def test_real_page_parameter_and_overlap(self):
        calls = []
        def fake(client, url, **kwargs):
            calls.append(url)
            if url == artmore.LIST_URL+"?page=1":
                return listing(1, "진행중")
            if url == artmore.LIST_URL+"?page=2":
                return listing(1, "진행중")+listing(2, "종료")
            return ""
        with patch.object(artmore, "fetch_text", side_effect=fake):
            rows = artmore.fetch_opportunities(max_pages=2)
        self.assertEqual([x["external_id"] for x in rows], ["1","2"])
        self.assertEqual(len(calls), 4)
