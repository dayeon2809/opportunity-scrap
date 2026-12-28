import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit

ALLOWED_GENRES = {"dance", "music", "theatre_musical", "traditional", "visual", "interdisciplinary", "culture_planning", "all"}


def _valid_url(value) -> bool:
    parsed = urlsplit(str(value or ""))
    return parsed.scheme in {"http", "https"} and bool(parsed.hostname)


def _valid_date(value) -> bool:
    if not value:
        return False
    try:
        datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return True
    except ValueError:
        return False


def domestic_instant(value):
    instant = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return instant if instant.tzinfo else instant.replace(tzinfo=timezone(timedelta(hours=9)))


def domestic_status(row, now=None):
    now = now or datetime.now(timezone.utc)
    period = (row.get("raw_data") or {}).get("period_text", "")
    title = row.get("title") or ""
    label = f"{title} {period}"
    if row.get("source") == "artmore":
        badge = re.sub(r"\s+", "", (row.get("raw_data") or {}).get("listing_status") or "")
        if badge in {"종료", "마감", "채용마감", "접수마감", "접수종료"}:
            return "closed"
        if badge in {"취소", "채용취소"}:
            return "cancelled"
        if badge and badge not in {"진행중", "모집중", "접수중"}:
            return "unknown"
    if re.search(r"\[(?:접수|신청|모집)\s*마감\]|^(?:접수|신청|모집)\s*마감$", title.strip()) or re.fullmatch(r"(?:접수|신청|모집)\s*마감", str(period).strip()):
        return "closed"
    if re.search(r"(?:모집|접수|공고|사업)\s*취소|취소\s*공고", label):
        return "cancelled"
    if re.search(r"(?:모집|접수|신청)\s*(?:종료|마감완료)|조기\s*마감(?:됨|되었습니다|완료|$)|예산\s*소진\s*종료", label):
        return "closed"
    if _valid_date(row.get("deadline")):
        end = domestic_instant(row["deadline"])
        if (len(str(row["deadline"])) == 10 or (row.get("raw_data") or {}).get("deadline_date_only")) and now.astimezone(end.tzinfo).date() == end.date():
            return "unknown"
        if end <= now:
            return "closed"
        if _valid_date(row.get("application_start_at")) and domestic_instant(row["application_start_at"]) > now:
            return "upcoming"
        return "open"
    if re.search(r"상시\s*(?:모집|접수|신청)|연중\s*(?:상시|모집|접수)", period):
        return "rolling"
    return "unknown"


def validate_opportunity(row: dict) -> list[str]:
    reasons = []
    for key in ("source", "external_id", "title", "organization"):
        if not str(row.get(key) or "").strip():
            reasons.append(f"missing:{key}")
    if row.get("organization") == "기관 미상":
        reasons.append("invalid:organization")
    if not _valid_url(row.get("source_url")):
        reasons.append("invalid:source_url")
    if not _valid_url(row.get("application_url") or row.get("original_publisher_url")):
        reasons.append("invalid:application_url")
    required = ("deadline",) if row.get("opportunity_type") == "job" else ("application_start_at", "deadline")
    if domestic_status(row) == "rolling":
        required = ()
    for key in required:
        if not _valid_date(row.get(key)):
            reasons.append(f"invalid:{key}")
    if _valid_date(row.get("application_start_at")) and _valid_date(row.get("deadline")):
        start = domestic_instant(row["application_start_at"])
        end = domestic_instant(row["deadline"])
        if end < start:
            reasons.append("invalid:date_range")
    if any(genre not in ALLOWED_GENRES for genre in row.get("art_genres", [])):
        reasons.append("invalid:art_genres")
    return sorted(set(reasons))

