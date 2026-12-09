import re
from datetime import datetime, timezone

from core.global_dates import KST, deadline_instant, extract_schedule, lifecycle
from core.global_enrich import ELIGIBILITY_BOOL, ELIGIBILITY_TEXT, FUNDING_BOOL, FUNDING_TEXT, WORK_BOOL, WORK_TEXT
from core.global_taxonomy import GENRES, LEGACY_GENRES, TYPES, genres_for, opportunity_type
from core.normalize import canonicalize_url, clean_text, normalize_opportunity

ACTIVE = {"open", "closing_soon", "rolling"}
KOREA = r"(?:South Korea(?:n)?|Republic of Korea|Korean (?:citizens|nationals|residents|artists)|韓国|韓國|韩国|한국)"
UNIVERSAL = (
    r"(?:any|all|regardless of) nationalit(?:y|ies)|(?:no|without) nationality restrict\w*|"
    r"(?:apply|applicants?|artists?|practitioners?|participants?|applications?).{0,38}(?:from (?:all countries|any country|around the world|all over the world|worldwide)|worldwide (?:can|may|are eligible))|"
    r"(?:of|from) any (?:nationality|country)|may be based anywhere in the world|"
    r"(?:open to|welcomes?) (?:local and |national and )?international (?:artists|applicants|practitioners)|"
    r"(?:national and |local and )?international artists.{0,85}(?:are eligible|may apply|can apply)|"
    r"(?:invites?|welcomes?) applications from .{0,85}internationally|"
    r"(?:invites?|welcomes?) .{0,35}and international (?:artists|applicants)|"
    r"artistas de cualquier nacionalidad|candidatos de cualquier nacionalidad|"
    r"looking for international .{0,35}performance proposals|"
    r"all nationalities (?:are )?(?:welcome|eligible)|toutes nationalités|sans restriction de nationalité|国籍不問|不限國籍|不限国籍"
)
RESTRICTION = (
    r"(?:only|exclusively) (?:open |available )?to .{0,65}(?:residents?|citizens?|nationals?|artists? based)\b|"
    r"(?:only|exclusively) (?:artists? |applicants? )?(?:from|based in|living in) .{0,65}|"
    r"(?:applicants?(?: and potential collaborators)?|participants?|you) (?:must|need to) be (?:a |an )?"
    r"(?:citizen|resident|national|based in|living in|[A-Z]{2,3} residents?).{0,80}|"
    r"(?:primary residence(?: and place of work)?|residency) (?:must be|is) (?:located |based )?in.{0,70}|"
    r"(?:open|available) (?:only |exclusively )?to .{0,60}(?:citizens?|permanent residents?|nationals?)\b"
)
CONDITIONAL = r"(?:must|required to|provided that|subject to|only if).{0,95}(?:partner|collaborat|residen|based in|trained in|local host|sponsor|funding)"
KOREA_ACCESS = rf"(?:open to|eligible applicants include|citizens of|nationalities including)[^.!?]{{0,45}}{KOREA}|{KOREA}[^.!?]{{0,45}}(?:may apply|can apply|are eligible|are welcome)"
KOREA_EXCLUDED = rf"(?:except|excluding|not open to)[^.!?]{{0,60}}{KOREA}|{KOREA}[^.!?]{{0,40}}(?:cannot apply|are not eligible|are excluded)"
CANCELLED = re.compile(
    r"(?:this (?:open call|programme|program|residency)|the call|applications?) (?:has been|have been|is|are) cancelle?d|"
    r"(?:call|residency) (?:cancellation|cancelled)|募集を中止|取消徵件", re.I,
)
CLOSED = re.compile(
    r"(?:applications?|submissions?) (?:are|is) (?:now )?closed|application period (?:has )?ended|"
    r"(?:applications?|submissions?) (?:are|is) no longer (?:open|being accepted)|application closed|"
    r"bewerbungsprozess.{0,90}ist beendet|応募受付終了|募集終了|candidatures? (?:est |sont )?closes?|"
    r"inscrições encerradas|applications? for the 20\d{2} .{0,30} (?:are|have) (?:now )?closed", re.I,
)
ROLLING = r"(?:applications?|submissions?) (?:are accepted|accepted|reviewed|are open).{0,25}(?:year[- ]round|on a rolling basis|throughout the year|at any time)"


def quote_for(pattern, text):
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    start = max(text.rfind(mark, 0, match.start()) for mark in (". ", "! ", "? "))
    end = min((index for mark in (". ", "! ", "? ") if (index := text.find(mark, match.end())) >= 0),
              default=len(text))
    return text[max(start + (2 if start >= 0 else 1), match.start() - 45):min(end + 1, match.end() + 95)].strip()


def korea_status(text, eligibility, evidence):
    excluded = quote_for(KOREA_EXCLUDED, text)
    if excluded:
        return "ineligible", excluded
    positive = quote_for(KOREA_ACCESS, text)
    universal = quote_for(UNIVERSAL, text)
    negative = quote_for(RESTRICTION, text)
    explicit_group = quote_for(r"\bmust\s*:?[^.!?]{0,35}identify as Australian First Nations\b", text)
    if explicit_group and not positive:
        return "ineligible", explicit_group
    conditional = quote_for(CONDITIONAL, text)
    model_quote = evidence.get("korea_status")
    if model_quote:
        positive = positive or quote_for(KOREA_ACCESS, model_quote)
        universal = universal or quote_for(UNIVERSAL, model_quote)
        negative = negative or quote_for(RESTRICTION, model_quote)
        conditional = conditional or quote_for(CONDITIONAL, model_quote)
    if negative:
        if re.search(KOREA, negative, re.I) and re.search(KOREA_ACCESS, negative, re.I):
            return ("conditional" if conditional else "eligible"), negative
        if universal or positive or re.search(r"\b(?:residents?|based|living)\b", negative, re.I):
            return "conditional", negative
        return "ineligible", negative
    restriction = evidence.get("residence_restriction") or evidence.get("nationality_restriction")
    if restriction and eligibility.get("korea_status") in {"ineligible", "conditional"}:
        if conditional or re.search(KOREA, restriction, re.I):
            return "conditional", restriction
        # A model label alone cannot determine a restrictive outcome.
        return "unknown", restriction
    if positive or universal:
        if conditional and re.search(r"partner|local host|trained in|funding", conditional, re.I):
            return "conditional", conditional
        return "eligible", positive or universal
    if conditional and re.search(r"local .{0,12}(?:partner|host)|trained in|resident of|based in", conditional, re.I):
        return "conditional", conditional
    return "unknown", None


def _supported(pattern, text):
    boundary = r"[^.!?•]{0,70}"
    denied = quote_for(
        rf"(?:{pattern}){boundary}(?:will not be|is not|are not) (?:paid|covered|provided|included)|"
        rf"(?:does not cover|does not include:?|no support for){boundary}(?:{pattern})",
        text,
    )
    if denied:
        return False, denied
    evidence = quote_for(
        rf"(?:{pattern})\s*(?:(?:and (?:board|meals) )?(?:will be|is|are) )?(?:paid|covered|provided|included|reimbursed)\b|"
        rf"(?:provide[s]?|includes?|covers?|reimburses?|funds?){boundary}(?:{pattern})|"
        rf"• (?:\d+ weeks? )?(?:{pattern})[^•]{{0,80}}",
        text,
    )
    if evidence and not re.search(r"\b(?:not|no|own|may|might|usually|fee includes|self-funded|subject to)\b", evidence, re.I):
        return True, evidence
    return None, None


def _status(details, now):
    return lifecycle(details["schedule"], now=now, cancelled=details["schedule"].get("cancelled"),
                     explicitly_closed=details["schedule"].get("closed"))


def normalize_global(raw, entry, *, now=None, enrichment=None):
    now = now or datetime.now(timezone.utc)
    ai = enrichment or {}
    evidence = ai.get("evidence", {})
    text = clean_text(raw["text"])
    eligibility_text = clean_text(raw.get("eligibility_text") or raw["text"])
    schedule, schedule_evidence = extract_schedule(raw["text"])
    for key, value in ai.get("schedule", {}).items():
        schedule.setdefault(key, value)
    schedule_evidence.update({k: v for k, v in evidence.get("schedule", {}).items() if k not in schedule_evidence})
    rolling = quote_for(raw.get("rolling_pattern") or ROLLING, text)
    closed = quote_for(CLOSED.pattern, clean_text(f'{raw["title"]} {raw["text"][:2400]}'))
    cancelled = quote_for(CANCELLED.pattern, clean_text(f'{raw["title"]} {raw["text"][:2400]}'))
    for key, quote in (("rolling", rolling), ("closed", closed), ("cancelled", cancelled)):
        if quote:
            schedule[key] = True
            schedule_evidence[key] = quote
    if schedule.get("application_start_date") and schedule.get("deadline_date"):
        if schedule["application_start_date"] > schedule["deadline_date"]:
            schedule["application_start_date"] = None
            schedule_evidence.pop("application_start_date", None)
    exact = deadline_instant(schedule)
    schedule = {**{k: None for k in (
        "published_date", "application_start_date", "deadline_date", "deadline_time", "deadline_timezone",
        "result_date", "program_start_date", "program_end_date", "rolling", "closed", "cancelled",
    )}, **schedule}
    schedule["deadline_at"] = exact.isoformat() if exact else None
    schedule["deadline_kst"] = exact.astimezone(KST).isoformat() if exact else None
    tags = genres_for(f'{raw["title"]} {text}')
    for code, quote in ai.get("genre_tags", {}).items():
        ko, en, _ = GENRES[code]
        tags[code] = {"code": code, "ko": ko, "en": en, "original": quote}
    kind = ai.get("opportunity_type") or opportunity_type(raw["listing_title"], text, raw.get("default_type"))

    eligibility = dict.fromkeys((*ELIGIBILITY_TEXT, *ELIGIBILITY_BOOL, "submission_materials", "applicant_types"))
    eligibility.update(ai.get("eligibility", {}))
    eligibility_facts = dict(evidence.get("eligibility", {}))
    status, eligibility_quote = korea_status(eligibility_text, eligibility, eligibility_facts)
    eligibility["korea_status"] = status
    eligibility["korea_evidence"] = eligibility_quote
    eligibility["korea_evidence_url"] = raw["evidence_url"] if eligibility_quote else None
    eligibility["korean_national_artists_allowed"] = {"eligible": True, "ineligible": False}.get(status)
    if eligibility["international_artists_allowed"] is None and quote_for(UNIVERSAL, eligibility_text):
        eligibility["international_artists_allowed"] = True
        eligibility_facts["international_artists_allowed"] = quote_for(UNIVERSAL, eligibility_text)

    work = {**dict.fromkeys((*WORK_TEXT, *WORK_BOOL, "genre_codes")), **ai.get("work", {})}
    work_facts = dict(evidence.get("work", {}))
    work_quote = quote_for(
        r"(?:submit|present|seeking|looking for|call for|submit your) (?:\w+ ){0,4}(?:works|performances|productions|choreograph\w*)|"
        r"\bcompleted (?:works|productions)|pitch (?:a|your|new) (?:work|works|production)|"
        r"(?:submit|enter) (?:\w+ ){0,4}(?:artworks?|projects?|installations?|films?)|"
        r"submit (?:an? |their |your )?(?:exhibition|performance|curatorial project|program(?:me)? proposals?)|"
        r"propose progr(?:am|amm)es for|proposed (?:piece|performance) (?:and|must|can)|performance proposals", text,
    )
    if work_quote:
        eligibility["applicant_types"] = sorted(set(eligibility["applicant_types"] or []) | {"work"})
        work_facts["work_application"] = work_quote
    for key, rule in {
        "finished_work_allowed": r"(?:completed|finished|existing) (?:works|productions) (?:are|may be) (?:eligible|accepted|submitted)",
        "development_work_allowed": r"works in progress (?:are|may be) (?:eligible|accepted|submitted)",
        "premiere_required": r"(?:must be|requires?) (?:a |an )?(?:world |national )?premiere",
        "previously_performed_allowed": r"previously (?:performed|presented) (?:works|productions) (?:are|may be) (?:eligible|accepted)",
        "tourable_work_required": r"works? (?:must be|should be) (?:available|ready|able) to tour|performance crew is available for touring",
    }.items():
        if work[key] is None and (quote := quote_for(rule, text)):
            work[key], work_facts[key] = True, quote

    if work["duration_limit"] is None and (duration := quote_for(
        r"(?:proposed piece|performances?|works?).{0,65}(?:must be|should be).{0,30}\d+(?:\s*[–-]\s*\d+)?\s*minutes", text,
    )):
        work["duration_limit"] = clean_text(re.search(r"\d+(?:\s*[–-]\s*\d+)?\s*minutes", duration, re.I).group())
        work_facts["duration_limit"] = duration
    funding = {**dict.fromkeys((*FUNDING_TEXT, *FUNDING_BOOL, "grant_amount", "grant_currency", "benefits_ko")), **ai.get("funding", {})}
    funding_facts = dict(evidence.get("funding", {}))
    if funding["own_costs"] is None and (self_funded := quote_for(r"\bself-funded programme\b|\bself-funded residency\b", text)):
        funding["own_costs"] = self_funded
        funding_facts["own_costs"] = self_funded
    for key, concept in {
        "airfare": r"airfares?|(?:round.trip |return )flights?|international air travel", "accommodation": r"accommodation|lodging|housing",
        "performance_fee": r"performance fees?|artist performance fees?", "transportation": r"local transport(?:ation)?",
        "meals": r"meals|per diem", "production": r"production costs?|production budget", "visa": r"visa (?:costs?|fees?|support)",
    }.items():
        if funding[key] is None:
            funding[key], quote = _supported(concept, text)
            if quote:
                funding_facts[key] = quote
    if funding["own_costs"] and re.search(r"\bself-funded\b", funding["own_costs"], re.I) and funding["accommodation"]:
        if not re.search(r"(?:free|complimentary|no charge|no cost)", funding_facts.get("accommodation", ""), re.I):
            funding["accommodation"] = None
            funding_facts.pop("accommodation", None)
    details = {
        "version": 1, "title_original": raw["title"], "title_ko": ai.get("title_ko"),
        "summary_ko": ai.get("summary_ko"), "language": ai.get("language") or raw.get("language"),
        "organizer": ai.get("organization") or raw.get("organization"),
        "country": ai.get("country") or raw.get("country"), "city": ai.get("city") or raw.get("city"),
        "region": ai.get("region") or raw.get("region"), "edition": ai.get("edition"),
        "opportunity_type": kind, "priority": TYPES[kind][0], "genre_tags": list(tags.values()),
        "official_url": raw["official_url"], "official_aliases": raw.get("official_aliases", []), "official_verified": bool(raw["official_url"]),
        "application_url": raw["application_url"], "application_verified": raw["application_verified"],
        "image_url": raw["thumbnail_url"], "eligibility": eligibility, "work": work, "funding": funding,
        "schedule": schedule, "last_verified_date": now.astimezone(KST).date().isoformat(), "is_official_source": raw["is_official_source"],
        "evidence_url": raw["evidence_url"],
        "evidence": {**evidence, "schedule": schedule_evidence, "eligibility": eligibility_facts,
                     "work": work_facts, "funding": funding_facts},
    }
    details["status"] = _status(details, now)
    row = normalize_opportunity({
        "source": raw["source"], "external_id": raw["external_id"], "title": details["title_ko"] or raw["title"],
        "organization": details["organizer"] or entry["name"], "source_url": raw["source_url"],
        "original_publisher_url": raw["official_url"], "application_url": raw["application_url"] if raw["application_verified"] else None,
        "opportunity_type": "job" if kind == "job" else "grant" if kind in {"grant", "travel_support"} else "other",
        "region": details["region"], "summary": details["summary_ko"], "thumbnail_url": details["image_url"],
        "art_genres": sorted({LEGACY_GENRES[code] for code in tags if code in LEGACY_GENRES}),
        "deadline": schedule["deadline_at"], "global_details": details,
    })
    row["source_url"] = raw["source_url"]
    row["original_publisher_url"] = raw["official_url"]
    row["application_url"] = raw["application_url"] if raw["application_verified"] else None
    row["canonical_source_url"] = canonicalize_url(raw["official_url"] or raw["source_url"])
    return row


def refresh_status(row, now=None):
    details = row["global_details"]
    previous = details["status"]
    details["status"] = _status(details, now)
    return previous != details["status"]
