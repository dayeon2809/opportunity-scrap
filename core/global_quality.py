"""Evidence-backed fields shared by the local audit and the export contract."""

import re
from decimal import Decimal

from core.global_opportunity import korea_status, quote_for
from core.global_taxonomy import genres_for
from core.normalize import clean_text

MATCH_FIELDS = (
    "eligible_genres", "work_format", "work_duration", "performer_count", "technical_requirements",
    "premiere_requirement", "touring_available", "korea_eligibility", "eligibility_evidence",
    "funding_amount", "travel_support", "accommodation_support", "application_fee",
    "production_support", "performance_fee_amount", "production_budget",
)
CURRENCY = {"€": "EUR", "£": "GBP", "US$": "USD", "CA$": "CAD", "A$": "AUD", "NT$": "TWD", "¥": None}
CODE = r"EUR|USD|GBP|CAD|AUD|TWD|JPY|HKD|SGD|NZD|CHF|THB|MYR|ZAR|BRL|MXN|AED"
AMOUNT = r"\d+(?:,\d{3})*(?:\.\d{1,2})?(?![\d.,])"
MONEY = re.compile(
    rf"(?P<prefix>US\$|CA\$|NT\$|A\$|[€£¥]|\b(?:{CODE})\b)\s*(?P<first>{AMOUNT})"
    rf"|(?P<second>{AMOUNT})\s*(?P<suffix>€|£|\b(?:{CODE})\b)", re.I,
)
CAP = r"(?:up to|does not exceed|will not exceed|maximum(?: of)?|at most|no more than|jusqu.à|hasta)"
EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
FORMATS = {
    "live_performance": r"live performances?|performance[- ]based project",
    "installation": r"installations?|site[- ]specific art",
    "screen_based": r"screen[- ]based|film screening|moving.image works?|short films?",
    "fulldome": r"fulldome|dome (?:works?|projection)",
    "immersive_xr": r"virtual reality|augmented reality|mixed reality|\b(?:XR|AR|VR)\b",
    "online": r"online presentation|web[- ]based",
}


def redacted_quote(text):
    return EMAIL.sub("[email]", clean_text(text or ""))[:240]


def _capture(pattern, text):
    match = re.search(pattern, text, re.I)
    return clean_text(match.group()) if match else None


def _qualification(pattern, text):
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    span = text[match.start():match.end()]
    return clean_text(span)


def _numeric_requirement(text, unit):
    patterns = (
        (rf"(?:between\s+)?(\d+)\s*(?:–|—|-|to|and)\s*(\d+)\s*(?:{unit})\b", "range"),
        (rf"{CAP}\s*[:]?\s*(\d+)\s*(?:{unit})\b|(?:maximum|limit)[^.;]{{0,20}}(?:{unit})\s*[:]?\s*(\d+)\b", "maximum"),
        (rf"(?:at least|minimum(?: of| duration)?|no less than)\s*[:]?\s*(\d+)\s*(?:{unit})\b", "minimum"),
    )
    matches = []
    for pattern, kind in patterns:
        for match in re.finditer(pattern, text, re.I):
            numbers = [int(value) for value in match.groups() if value is not None]
            if kind == "range" and numbers[0] > numbers[1]:
                continue
            matches.append((
                numbers[0] if kind != "maximum" else None,
                numbers[-1] if kind != "minimum" else None,
                clean_text(match.group()),
            ))
    if len({(low, high) for low, high, _ in matches}) != 1:
        return None, None
    minimum, maximum, quote = matches[0]
    return {"minimum": minimum, "maximum": maximum}, quote


def _symbol(code):
    return CURRENCY.get(code.upper(), code.upper())


def money_from_quote(quote, *, category):
    matches = list(MONEY.finditer(quote))
    if len(matches) != 1:
        return None
    match = matches[0]
    code = _symbol(match["prefix"] or match["suffix"])
    if not code:
        return None
    amount = str(Decimal((match["first"] or match["second"]).replace(",", "")))
    return {"amount": amount, "currency": code, "basis": "maximum" if re.search(CAP, quote, re.I) else "stated",
            "kind": category}


def _support(text, concept):
    negative = _capture(
        rf"(?:does not (?:cover|include)|will not (?:pay|cover|reimburse)|no (?:funding |support )?for)"
        rf"[^.!?;]{{0,40}}(?:{concept})|(?:{concept}) (?:will not be|is not|are not) (?:covered|provided|reimbursed)",
        text,
    )
    positive = _capture(
        rf"(?:will cover|provides?|reimburses?|is responsible for|will be paid)[^.!?;]{{0,65}}(?:{concept})|"
        rf"(?:{concept})(?: (?:and (?:board|meals|accommodation)))? (?:are|is|will be) (?:provided|covered|paid|reimbursed)|"
        rf"free (?:{concept})",
        text,
    )
    # An ostensibly positive clause can be part of an explicit exclusion.
    if negative and positive:
        return None, None
    if negative:
        return False, negative
    prefix = text[max(0, text.lower().find(positive.lower()) - 35):text.lower().find(positive.lower())] if positive else ""
    if positive and not re.search(r"\b(?:not|usually|may|might|participants must|self.funded|fee includes|not be able to)\b",
                                  prefix + positive, re.I):
        return True, positive
    return None, None


def matching_fields(text, url, *, eligibility_text=None, curated=None):
    data = dict.fromkeys(MATCH_FIELDS)
    data["korea_eligibility"] = "unknown"
    details = {"application_units": None, "airfare_support": None, "performance_fee": None}
    evidence = {}

    def assign(field, value, quote):
        if value is None or not quote:
            return
        (data if field in data else details)[field] = value
        evidence[field] = {"url": url, "quote": redacted_quote(quote)}

    text = clean_text(text)
    eligibility = clean_text(eligibility_text or text)
    status, quote = korea_status(eligibility, {}, {})
    if status != "unknown":
        assign("korea_eligibility", status, quote)
    call_clause = _qualification(
        r"(?:eligible genres? include|will accept only|open to works (?:in|of)|"
        r"any style of dance|invites? [^.;]{0,85}working in|"
        r"(?:accepted|eligible) (?:genres?|formats?|disciplines?)\s*[:–-])[^.;!?]{0,200}", text,
    )
    if call_clause:
        assign("eligible_genres", sorted(genres_for(call_clause)) or None, call_clause)
        formats = [key for key, regex in FORMATS.items() if re.search(regex, call_clause, re.I)]
        assign("work_format", formats or None, call_clause)
    for field, unit in (("work_duration", r"(?:min(?:utes?)?\.?|minutes?)"),
                        ("performer_count", r"(?:performers?|dancers?|(?:travel(?:l?ing)? )?team members?)")):
        value, quote = _numeric_requirement(text, unit)
        if field != "work_duration" or (
            quote and re.search(
                r"(?:work|piece|duration|performance|film|running time)[^.!?]{0,140}" + re.escape(quote), text, re.I,
            )
        ):
            assign(field, value, quote)
    for regexp, value in (
        (r"no (?:world |national )?premiere (?:is )?required|premiere is not required", "not_required"),
        (r"(?:works?|pieces?) (?:must have|have to have) premiered", "prior_premiere_required"),
        (r"(?:must be|requires?|must have) (?:a |an )?(?:world |national )?premiere", "premiere_required"),
    ):
        if quote := _capture(regexp, text):
            assign("premiere_requirement", value, quote)
            break
    if quote := _capture(r"(?:works?|crew|performers?) (?:is|are|must be|should be) (?:available|ready|able) (?:to tour|for touring)|ready to tour in 20\d{2}", text):
        assign("touring_available", True, quote)

    if quote := _capture(r"(?:must (?:be )?(?:encoded|compatible|technically adaptable)|shall be compatible)[^.;]{0,120}", text):
        assign("technical_requirements", [quote], quote)
    for field, concept in {
        "airfare_support": r"international (?:airfare|flights?)|airfares?|flights?",
        "travel_support": r"travel (?:costs|expenses|and accommodation)|round.trip (?:transport|travel)|airfares?",
        "accommodation_support": r"accommodation|lodging|housing",
        "performance_fee": r"performance fees?",
        "production_support": r"production costs?|production expens(?:e|es)|production budgets?",
    }.items():
        value, quote = _support(text, concept)
        assign(field, value, quote)

    if quote := _capture(
        r"(?:application|submission|entry) fee\s*(?:is|of|:)?\s*[^.;]{1,38}|(?:no|free) (?:application|submission|entry) fee",
        text,
    ):
        if re.search(r"\bno\b|\bfree\b", quote, re.I):
            assign("application_fee", {"amount": "0", "currency": None, "basis": "stated", "kind": "application_fee"}, quote)
        else:
            assign("application_fee", money_from_quote(quote, category="application_fee"), quote)
    for field, category, label in (
        ("performance_fee_amount", "performance_fee", r"performance fee"),
        ("production_budget", "production", r"production (?:grant|funding)|(?:receive|provides?|offers?) (?:a )?production budget"),
    ):
        if quote := _capture(rf"(?:{label})\s*(?:of|is|:)?\s*[^.;]{{1,45}}", text):
            assign(field, money_from_quote(quote, category=category), quote)
    for category, label in (("grant", r"project grant|(?:artist |production )?stipend|project funding|production support"),
                            ("performance_fee", r"performance fee"), ("prize", r"grand prize|prize money")):
        if quote := _capture(rf"(?:{label})\s*(?:of|is|:)?\s*[^.;]{{1,45}}", text):
            if amount := money_from_quote(quote, category=category):
                assign("funding_amount", amount, quote)
                break

    clause = _capture(
        r"(?:open to|who can apply\s*[:?]?|applications? (?:are )?(?:open to|invited from)|invites?)[^.!?]{0,150}", eligibility,
    )
    if clause:
        units = [
            key for key, pattern in (
                ("individual", r"individual(?:s| artists?)|solo artists?"),
                ("group", r"collectives?|companies|dance groups?|teams?"),
            )
            if re.search(pattern, clause, re.I)
        ]
        work = _capture(r"(?:applicants? must (?:submit|propose)|invites? proposals for|submit(?: your)?|proposed)"
                        r"[^.!?]{0,35}(?:works?|pieces?|performances?|projects?)", text)
        assign("application_units", units + (["work"] if work else []) or None,
               quote_for(re.escape(clause), eligibility) or clause)
    elif work := _capture(r"(?:proposed piece|submit (?:a |your )?work|performance proposals)[^.!?]{0,80}", text):
        assign("application_units", ["work"], work)

    # Curated evidence is re-matched against the current document on every audit.
    for field, rule in (curated or {}).items():
        if field in {*MATCH_FIELDS, *details} and field != "eligibility_evidence":
            if matched := _capture(rule["pattern"], text):
                assign(field, rule["value"], matched)
    data["eligibility_evidence"] = evidence.get("korea_eligibility")
    return {**data, **details, "evidence": evidence}
