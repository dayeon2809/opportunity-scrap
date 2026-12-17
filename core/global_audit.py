"""Recheck saved records without changing the original crawl or invoking external AI."""

import json
import re

from pypdf.errors import PdfReadError
from requests.exceptions import RequestException
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from functools import partial
from hashlib import sha256
from pathlib import Path

from core.global_dates import KST, deadline_instant, deadline_parts, lifecycle, timezone_for
from core.global_dedupe import edition_key, representatives
from core.global_opportunity import ACTIVE, normalize_global
from core.global_quality import matching_fields, redacted_quote
from core.global_readiness import quality, readiness_fields
from core.global_stage import _official_key
from core.normalize import canonicalize_url, clean_text
from crawlers.global_sources import _html_record, _pdf_record, _scope, _soup
from crawlers.public_http import CrawlError, PublicHTTP, public_url, site

RULES = Path(__file__).resolve().parents[1] / "config" / "global_review.json"
EMAIL_SUBMISSION = re.compile(
    r"(?:send|submit|email|e-mail) (?:the |your |applications? |proposals? )?"
    r"[^.!?]{0,105}(?:by e-?mail|via e-?mail|to (?:our )?e-?mail)|"
    r"(?:apply|submit|applications?) (?:by|via) e-?mail|"
    r"(?:submit|send) (?:this form|your application|applications?|your proposal)[^.!?]{0,55} to [\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", re.I,
)
FORM_CLOSED = re.compile(
    r"no longer accepting (?:responses|submissions|applications)|this form is (?:currently )?closed|"
    r"the application period (?:has )?ended|no longer available for submissions", re.I,
)
PORTALS = {"filmfreeway.com", "eventotron.com"}
FORM_HINTS = re.compile(r"(?:jotform|forms\.gle|docs\.google\.com/(?:forms|document)|tally\.so|slideroom|submittable|"
                        r"forms\.cloud\.microsoft|/forms?/|filmfreeway|zfrmz\.eu|fluxx\.io|airtable\.com|eventotron\.com|cognitoforms\.com)", re.I)
STOP = {"the", "for", "and", "open", "call", "art", "artist", "application", "residency", "program", "international"}
BAD_TITLE = re.compile(r"^\s*(?:access denied|just a moment|page not found|forbidden|sign in|error 404)", re.I)


def review_config():
    config = json.loads(RULES.read_text(encoding="utf-8"))
    return {key: {canonicalize_url(url): value for url, value in config[key].items()}
            for key in ("official_sources", "rules")}


def _failure(error):
    reason = str(error)
    if "robots.txt" in reason or "source terms" in reason or re.search(r"HTTP (?:401|403|429)\b", reason):
        return "restricted"
    if re.search(r"HTTP (?:404|410)\b", reason):
        return "unavailable"
    return "unverified"


def _parse(document, entry, hint=""):
    parser = _pdf_record if document.content.startswith(b"%PDF") else _html_record
    return parser(document, entry, hint)


def _tokens(value):
    return {term for term in re.findall(r"[^\W\d_]{4,}", value.lower()) if term not in STOP}


def _matches_call(title, page, expected):
    old_years, old_editions = (set(values) for values in edition_key(title))
    new_years, new_editions = (set(values) for values in edition_key(page["title"]))
    if ((old_years and new_years and old_years.isdisjoint(new_years))
            or (old_editions and new_editions and old_editions.isdisjoint(new_editions))):
        return False
    if expected:
        return True
    tokens = _tokens(title)
    overlap = tokens & _tokens(page["title"] + " " + page["text"][:2200])
    return len(overlap) >= min(2, len(tokens)) and bool(overlap)


def _fetch_source(row, entry, config, http):
    previous = row["global_details"]
    listing_url = row["source_url"]
    curated_url = config["official_sources"].get(canonicalize_url(listing_url))
    candidates = [(url, True) for url in dict.fromkeys(filter(None, (
        curated_url, previous["official_url"], listing_url if previous["is_official_source"] else None,
    )))]
    listing, errors = None, []
    # The directory must also be fetched when an organizer publication is still missing.
    if not candidates:
        try:
            listing_doc = http.get(listing_url)
            listing = _parse(listing_doc, entry, previous["title_original"])
        except (CrawlError, ValueError, RequestException, PdfReadError) as error:
            return None, None, _failure(error), [{"stage": "source", "reason": str(error)}]
        candidates = [(url, False) for url in listing["officials"] if not FORM_HINTS.search(url)][:2]
    for url, expected in candidates:
        try:
            if FORM_HINTS.search(url):
                raise CrawlError("submission platform does not establish an organizer publication")
            document = http.get(url)
            destination = public_url(document.url)
            if not destination or not re.search(r"https?://[^/]+/[^?#]+", destination) and not expected:
                raise CrawlError("destination has no opportunity-specific path")
            if canonicalize_url(url) != canonicalize_url(document.url) and not re.search(r"https?://[^/]+/[^?#]+", document.url):
                raise CrawlError("redirect to home page")
            overrides = config["rules"].get(canonicalize_url(document.url), {})
            parse_entry = entry if site(document.url) == site(entry["url"]) else {}
            page = _parse(document, {**parse_entry, **overrides.get("parse", {})}, previous["title_original"])
            original_title = previous["title_original"]
            required = overrides.get("require_text")
            if required and not re.search(required, clean_text(page["text"]), re.I):
                raise CrawlError("opportunity evidence is missing from the publisher page")
            if not _matches_call(original_title, page, expected=expected):
                raise CrawlError("publisher document does not match the saved edition")
            return document, page, "verified", errors
        except (CrawlError, ValueError, RequestException, PdfReadError) as error:
            errors.append({"stage": "official", "reason": str(error), "state": _failure(error)})
    # Stored links can fail even if the syndicated page is still available.
    if listing is None and listing_url not in {url for url, _ in candidates}:
        try:
            listing = _parse(http.get(listing_url), entry, previous["title_original"])
        except (CrawlError, ValueError, RequestException, PdfReadError) as error:
            errors.append({"stage": "source", "reason": str(error)})
    return None, listing, errors[-1].get("state", "unverified") if errors else "not_found", errors


def _check_application(http, document, page, rules, errors):
    candidates = list(dict.fromkeys([*rules.get("application_urls", []), *page["applications"]]))
    failures = []
    for url in candidates[:3]:
        try:
            result = document if url == document.url else http.get(url)
            if result.content.startswith(b"%PDF"):
                return {"status": "form_download", "url": result.url}
            if re.search(r"/(?:login|signin|sign-in)(?:/|\?|$)", result.url, re.I):
                raise CrawlError("HTTP 401 sign-in required")
            soup = _soup(result)
            visible = clean_text(soup.get_text(" ", strip=True))
            title = soup.title.get_text(" ", strip=True) if soup.title else ""
            if FORM_CLOSED.search(visible):
                return {"status": "closed", "url": result.url}
            if not visible or BAD_TITLE.search(title):
                raise CrawlError("empty, sign-in or error page")
            status = "portal_reachable" if rules.get("application_portal") or site(result.url) in PORTALS else "reachable"
            return {"status": status, "url": result.url}
        except (CrawlError, ValueError, RequestException, PdfReadError) as error:
            reason = str(error)
            state = _failure(error)
            errors.append({"stage": "application", "state": state, "reason": reason})
            if "sign-in" in reason or re.search(r"HTTP 401\b", reason):
                restriction = "login_required"
            elif "robots.txt" in reason:
                restriction = "robots_policy"
            else:
                restriction = "access_restricted"
            failures.append({"status": state, "url": url, **({"restriction": restriction} if state == "restricted" else {})})
    text = clean_text(page["text"])
    if quote := (re.search(rules["application_email_pattern"], text, re.I) if rules.get("application_email_pattern") else None) or EMAIL_SUBMISSION.search(text):
        return {"status": "email_in_official_call", "url": None, "evidence": redacted_quote(quote.group())}
    if rules.get("form_on_official_page") and re.search(rules["form_on_official_page"], text, re.I):
        return {"status": "stated_on_official_page", "url": document.url}
    if failures:
        return failures[0]
    return {"status": "not_found", "url": None}


def _revalidated_schedule(detail, page, rules, now):
    schedule = dict(detail["schedule"])
    audit_evidence = dict(detail["evidence"]["schedule"])
    text = clean_text(page["text"])
    for field, rule in rules.get("schedule", {}).items():
        if match := re.search(rule["pattern"], text, re.I):
            if field == "deadline_date":
                day, clock, zone = deadline_parts(match.group())
                # Disambiguation rules use an exact phrase from the current official notice.
                schedule.update(deadline_date=rule.get("value", day), deadline_time=rule.get("time", clock),
                                deadline_timezone=rule.get("timezone", zone))
            else:
                schedule[field] = rule["value"]
            audit_evidence[field] = match.group()
    deadline_rule = rules.get("schedule", {}).get("deadline_date", {})
    boundary = deadline_rule.get("boundary") if "deadline_date" in audit_evidence and re.search(
        deadline_rule.get("pattern", "(?!)"), text, re.I,
    ) else None
    instant = deadline_instant(schedule)
    if boundary == "end_of_day" and (zone := timezone_for(schedule.get("deadline_timezone"))):
        day_after = date.fromisoformat(schedule["deadline_date"]) + timedelta(days=1)
        instant = datetime.combine(day_after, time.min, tzinfo=zone)
    schedule["deadline_boundary"] = boundary or schedule.get("deadline_boundary")
    schedule["deadline_at"] = instant.isoformat() if instant else None
    schedule["deadline_kst"] = instant.astimezone(KST).isoformat() if instant else None
    status = lifecycle(schedule, now=now, cancelled=schedule["cancelled"], explicitly_closed=schedule["closed"])
    if boundary and instant and not (schedule["cancelled"] or schedule["closed"] or status == "upcoming"):
        status = "closed" if instant <= now else "closing_soon" if instant <= now + timedelta(days=7) else "open"
    return schedule, status, {field: redacted_quote(quote) for field, quote in audit_evidence.items()}



def _verification_documents(http, document, text, rules, errors):
    proofs = {}
    for item in rules.get("verification_documents", []):
        if not _scope(text, item["connection_pattern"]):
            continue
        try:
            source = http.get(item["url"])
            page = _parse(source, {}, item.get("title", "Official application guidelines"))
            proofs[item["url"]] = (source.url, clean_text(page["text"]))
        except (CrawlError, ValueError, RequestException, PdfReadError) as error:
            errors.append({"stage": "verification_document", "state": _failure(error), "reason": str(error)})
    return proofs

def inspect_opportunity(row, entry, config, http, now):
    previous = row["global_details"]
    result = {
        "source": row["source"], "external_id": row["external_id"], "title": previous["title_original"],
        "organizer": previous["organizer"], "type": previous["opportunity_type"], "country": previous["country"],
        "prior_status": previous["status"], "status": "unknown", "source_url": row["source_url"],
        "sources": previous["sources"], "official": {"status": "not_found", "url": None},
        "application": {"status": "not_verifiable", "url": None},
        "schedule": None, "schedule_evidence": {}, "matching": matching_fields("", None),
    }
    document, page, official_status, errors = _fetch_source(row, entry, config, http)
    result["official"] = {"status": official_status, "url": document.url if document else previous["official_url"]}
    result["issues"] = errors
    if not document:
        result["quality"] = quality(result)
        return result

    rules = config["rules"].get(canonicalize_url(document.url), {})
    application = _check_application(http, document, page, rules, errors)
    result["application"] = application
    text = _scope(page["text"], rules.get("record_section") or entry.get("record_section")) or page["text"]
    eligibility = _scope(page["text"], rules.get("eligibility_section") or entry.get("eligibility_section"))
    raw = {
        **row, "title": page["title"], "listing_title": previous["title_original"], "text": text,
        "eligibility_text": eligibility, "official_url": document.url, "evidence_url": document.url,
        "application_url": application["url"], "application_verified": application["status"] == "reachable",
        "is_official_source": previous["is_official_source"], "language": page["language"],
        "thumbnail_url": page["thumbnail_url"], "organization": rules.get("organizer") or previous["organizer"],
        "country": rules.get("country") or previous["country"] or entry.get("host_country"),
        "region": rules.get("region") or previous["region"] or entry.get("host_region"),
        "city": previous["city"], "default_type": previous["opportunity_type"],
        "rolling_pattern": entry.get("rolling_pattern"),
    }
    detail = normalize_global(raw, entry, now=now)["global_details"]
    schedule, status, evidence = _revalidated_schedule(detail, page, rules, now)
    if application["status"] == "closed" and status in ACTIVE:
        status = "unknown"
        errors.append({"stage": "application", "reason": "application form closed while notice appears active"})
    metadata = matching_fields(text, document.url, eligibility_text=eligibility, curated=rules.get("facts"))
    secondary = _verification_documents(http, document, text, rules, errors)
    qualification_conflict = False
    for item in rules.get("verification_documents", []):
        if item["url"] not in secondary:
            continue
        evidence_url, evidence_text = secondary[item["url"]]
        if item.get("closed_pattern") and (match := re.search(item["closed_pattern"], evidence_text, re.I)):
            status = "closed" if status != "cancelled" else status
            schedule["closed"] = True
            result["closure_evidence"] = {"url": evidence_url, "quote": redacted_quote(match.group())}
        criterion = item.get("eligibility")
        if not criterion or qualification_conflict:
            continue
        if match := re.search(criterion["pattern"], evidence_text, re.I):
            status_from_faq = criterion["value"]
            if metadata["korea_eligibility"] not in {"unknown", status_from_faq}:
                metadata["korea_eligibility"] = "unknown"
                metadata["eligibility_evidence"] = None
                metadata["evidence"].pop("korea_eligibility", None)
                errors.append({"stage": "eligibility", "reason": "Official documents provide conflicting conditions"})
                qualification_conflict = True
                continue
            evidence_item = {"url": evidence_url, "quote": redacted_quote(match.group())}
            metadata["korea_eligibility"] = status_from_faq
            metadata["eligibility_evidence"] = evidence_item
            metadata["evidence"]["korea_eligibility"] = evidence_item
    result["readiness"] = readiness_fields(text, document.url, metadata, rules, secondary)
    for field in ("official_edition", "official_identity"):
        if rules.get(field):
            result[field] = rules[field]
    localization = rules.get("localization", {})
    localized = localization if localization.get("pattern") and _scope(text, localization["pattern"]) else {}
    # Keep the normalized notice hash locally so the next audit can report edits without storing full text.
    content_hash = sha256(clean_text(text).encode("utf-8")).hexdigest()
    genres = metadata["eligible_genres"]
    if not genres and previous["is_official_source"]:
        genres = sorted(entry.get("genres", [])) or None
    result.update(
        title_ko=localized.get("title_ko"), summary_ko=localized.get("summary_ko"),
        city=localized.get("city") or detail["city"], region=detail["region"], genres=genres,
        last_verified_date=now.astimezone(KST).date().isoformat(), content_hash=content_hash,
    )
    result.update(status=status, title=detail["title_original"], country=detail["country"],
                  organizer=detail["organizer"], type=rules.get("type") or detail["opportunity_type"],
                  schedule=schedule, schedule_evidence=evidence, matching=metadata)
    result["quality"] = quality(result)
    return result


def _inspect_group(group, entries, config, blocked, now, delay):
    http = PublicHTTP(delay, blocked_sites=blocked)
    output = []
    try:
        for row in group:
            matching_source = next((link["id"] for link in row["global_details"]["sources"]
                                    if link["url"] == row["source_url"]), row["source"])
            entry = entries[matching_source]
            try:
                record = inspect_opportunity(row, entry, config, http, now)
            except (CrawlError, ValueError, KeyError, RequestException, PdfReadError) as error:
                record = {"source": row["source"], "external_id": row["external_id"], "title": row["title"],
                          "status": "unknown", "prior_status": row["global_details"]["status"],
                          "official": {"status": "unverified", "url": row["global_details"]["official_url"]},
                          "application": {"status": "not_verifiable", "url": None},
                          "matching": matching_fields("", None), "schedule": None,
                          "issues": [{"stage": "audit", "reason": str(error)}]}
            output.append(record)
    finally:
        http.close()
    return output


def summarize(records):
    active = [item for item in records if item["status"] in ACTIVE and item["official"]["status"] == "verified"]
    return {
        "reviewed": len(records), "official": dict(Counter(item["official"]["status"] for item in records)),
        "status": dict(Counter(item["status"] for item in records)),
        "application": dict(Counter(item["application"]["status"] for item in records)),
        "active_official": len(active),
        "active_reachable_application": sum(item["application"]["status"] == "reachable" for item in active),
        "active_korea_eligibility": dict(Counter(item["matching"]["korea_eligibility"] for item in active)),
        "active_work_submission": sum("work" in (item["matching"]["application_units"] or []) for item in active),
        "active_support": {key: sum(item["matching"][key] is True for item in active)
                           for key in ("airfare_support", "travel_support", "accommodation_support", "performance_fee")},
    }


def audit_rows(rows, entries, *, workers=8, delay=1.0, now=None):
    now = now or datetime.now(timezone.utc)
    config = review_config()
    groups = defaultdict(list)
    for row in representatives(rows):
        canonical = canonicalize_url(row["source_url"])
        destination = config["official_sources"].get(canonical) or row["global_details"]["official_url"] or row["source_url"]
        groups[site(destination)].append(row)
    blocked = {site(entry["url"]) for entry in entries.values() if entry["verification"] == "policy_restricted"}
    run = partial(_inspect_group, entries=entries, config=config, blocked=blocked, now=now, delay=delay)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        records = [record for group in executor.map(run, groups.values()) for record in group]
    records.sort(key=lambda record: (record["source"], record["external_id"]))
    verified = defaultdict(list)
    for record in records:
        record.setdefault("quality", quality(record))
        if record["official"]["status"] == "verified":
            verified[_official_key(record)].append(record)
    for duplicates in verified.values():
        winner = max(duplicates, key=lambda record: record["application"]["status"] == "reachable")
        for record in duplicates:
            if record is not winner:
                record["quality"] = quality(record, duplicate=True)
    return {"schema_version": 1, "checked_at": now.isoformat(), "summary": summarize(records), "records": records}
