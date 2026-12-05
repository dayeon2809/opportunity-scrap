import re
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}
TITLE_PREFIX = re.compile(r"^\s*(?:\[\s*(?:공고|모집|채용|지원사업|오디션)\s*\]|(?:공고|모집)\s*[:：-])\s*", re.I)

KST = timezone(timedelta(hours=9))


def _parse_iso(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_date_only(value) -> bool:
    """시각 없이 날짜만 있는 문자열인지("2026-12-21") — 시각이 있으면("2026-12-21T18:00") False."""
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value).strip()))


def _parse_deadline_kst(value):
    """⚠️ 실제 버그 수정(2026-12-05): 마감일을 시각/타임존 없이 그대로 UTC로 간주하면, 날짜만
    적힌 마감일("2026-12-21")이 자정(UTC)=오전 9시(KST)에 이미 마감된 것으로 잘못 판정된다.
    이 프로젝트가 다루는 공고는 전부 한국 기관이 한국 시간으로 공시하므로, 타임존이 없는
    값은 KST로 간주하고, 날짜만 있으면 "그날 23:59:59 KST까지 유효"로 해석한다(접수 마감일은
    보통 그날 자정이 아니라 그날이 끝나는 시점을 의미한다)."""
    dt = _parse_iso(value)
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt
    if _is_date_only(value):
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt.replace(tzinfo=KST)


def compute_lifecycle_status(application_start_at, deadline, now=None) -> str:
    """deadline/application_start_at 기준으로 공고의 생애주기를 판정한다.

    마감일이 없으면(상시 접수 등) "undated", 마감일이 지났으면 "closed",
    시작일이 아직 안 됐으면 "upcoming", 그 외는 "open". DB 컬럼 자체는 스크랩 시점에
    한 번만 쓰이고 그 뒤로 갱신되지 않던 실제 버그(마감된 공고가 계속 open으로 남음)를
    고치기 위해, 매 정규화/동기화 시점마다 이 값을 새로 계산해 덮어쓴다.
    """
    reference = now or datetime.now(timezone.utc)
    deadline_dt = _parse_deadline_kst(deadline)
    if deadline_dt is None:
        return "undated"
    if deadline_dt < reference:
        return "closed"
    start_dt = _parse_iso(application_start_at)
    if start_dt is not None:
        if start_dt.tzinfo is None:
            # 시작일은 "그날 끝까지 밀기" 보정이 필요 없다(마감일과 다름) — 타임존만 KST로 간주.
            start_dt = start_dt.replace(tzinfo=KST)
        if start_dt > reference:
            return "upcoming"
    return "open"


def clean_text(value) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"[\u200B-\u200D\uFEFF]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_title(value) -> str:
    text = TITLE_PREFIX.sub("", clean_text(value))
    text = re.sub(r"^(?:19|20)\d{2}(?:년(?:도)?)?\s*", "", text)
    return re.sub(r"[^\w가-힣]", "", text, flags=re.UNICODE).lower()


def normalize_organization(value) -> str:
    text = re.sub(r"^(?:재단법인|사단법인|주식회사|\(재\)|\(사\)|\(주\))\s*", "", clean_text(value))
    return re.sub(r"[^\w가-힣]", "", text, flags=re.UNICODE).lower()


def canonicalize_url(value, base=None) -> str:
    absolute = urljoin(base or "", clean_text(value))
    parsed = urlsplit(absolute)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return ""
    host = parsed.hostname.lower().removeprefix("www.")
    if parsed.port:
        host = f"{host}:{parsed.port}"
    query = [(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True) if key.lower() not in TRACKING_PARAMS]
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((parsed.scheme.lower(), host, path, urlencode(sorted(query)), ""))


def normalize_opportunity(row: dict) -> dict:
    result = dict(row)
    result["source"] = clean_text(result.get("source"))
    result["external_id"] = clean_text(result.get("external_id"))
    result["title"] = clean_text(result.get("title"))
    result["normalized_title"] = normalize_title(result["title"])
    result["organization"] = clean_text(result.get("organization"))
    result["normalized_organization"] = normalize_organization(result["organization"])
    result["source_url"] = canonicalize_url(result.get("source_url"))
    result["canonical_source_url"] = result["source_url"]
    original_url = clean_text(result.get("original_publisher_url"))
    application_url = clean_text(result.get("application_url"))
    result["original_publisher_url"] = canonicalize_url(original_url, result["source_url"]) if original_url else None
    result["application_url"] = canonicalize_url(application_url, result["source_url"]) if application_url else None
    result["target_audience"] = sorted({clean_text(item) for item in result.get("target_audience", []) if clean_text(item)})
    result["art_genres"] = sorted(set(result.get("art_genres") or ["all"]))
    for key in ("region", "summary", "description", "application_method", "contact", "thumbnail_url", "published_at", "application_start_at", "deadline"):
        result[key] = clean_text(result.get(key)) or None
    result.setdefault("opportunity_type", "other")
    result.setdefault("raw_data", {})
    result["lifecycle_status"] = compute_lifecycle_status(result.get("application_start_at"), result.get("deadline"))
    return result
