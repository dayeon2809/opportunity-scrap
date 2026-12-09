"""Evidence-backed fields and operational quality of a single call."""

import re

from core.global_opportunity import ACTIVE
from core.global_quality import money_from_quote, redacted_quote
from core.normalize import clean_text

SUPPORT = (
    "performance_fee", "airfare", "local_transport", "accommodation", "meals",
    "production", "creative_grant", "application_fee", "participation_fee", "own_costs",
)
MATCHING = (
    "genres", "format", "themes", "duration", "performers", "venue", "technical",
    "work_stage", "premiere", "touring", "video", "portfolio",
)
QUALIFICATIONS = ("nationality", "residency", "applicant_type", "age", "experience", "local_partner")
DIRECT_ROUTES = {"reachable", "stated_on_official_page", "email_in_official_call"}
PROOF_ROUTES = DIRECT_ROUTES | {"portal_reachable", "form_download"}


def quality(record, *, duplicate=False):
    status = record["status"]
    official = record["official"]["status"] if "official" in record else "verified"
    application = record["application"]["status"]
    eligibility = record["matching"]["korea_eligibility"]
    if duplicate or status in {"closed", "cancelled"} or eligibility == "ineligible":
        grade = "D"
    elif official != "verified" or status not in ACTIVE or application == "closed":
        grade = "C"
    elif application in DIRECT_ROUTES and eligibility in {"eligible", "conditional"} and record["matching"].get("eligibility_evidence"):
        grade = "A"
    else:
        grade = "B"
    return {"grade": grade, "official": official, "recruitment": status,
            "application": application, "korea_eligibility": eligibility, "duplicate": duplicate}


def _quote(text, pattern, url):
    match = re.search(pattern, text, re.I)
    return {"url": url, "quote": redacted_quote(match.group())} if match else None


def readiness_fields(text, url, metadata, rules, secondary):
    text = clean_text(text)
    evidence = metadata["evidence"]
    aliases = {
        "performance_fee": ("performance_fee", "performance_fee_amount"),
        "airfare": ("airfare_support", None), "accommodation": ("accommodation_support", None),
        "production": ("production_support", "production_budget"),
    }
    support = {name: {"stated": None, "amount": None, "evidence": None} for name in SUPPORT}
    for name, (flag, amount) in aliases.items():
        support[name] = {"stated": metadata.get(flag), "amount": metadata.get(amount),
                         "evidence": evidence.get(flag) or evidence.get(amount)}
    support["application_fee"] = {"stated": None, "amount": metadata.get("application_fee"),
                                  "evidence": evidence.get("application_fee")}
    if support["application_fee"]["amount"]:
        support["application_fee"]["stated"] = support["application_fee"]["amount"]["amount"] != "0"
    general = metadata.get("funding_amount")
    if general and general.get("kind") == "grant":
        support["creative_grant"] = {"stated": True, "amount": general, "evidence": evidence.get("funding_amount")}
    for name, label in (("local_transport", r"local (?:transport|transportation)"),
                        ("meals", r"meals|per diems?")):
        if proof := _quote(text, rf"(?:will cover|will provide|will reimburse) (?:[^.!?;]{{0,20}} )?(?:{label})", url):
            support[name] = {"stated": True, "amount": None, "evidence": proof}
    if proof := _quote(text, r"(?:participation|participant) fee\s*(?:is|of|:)\s*[^.;]{1,35}", url):
        support["participation_fee"] = {"stated": None, "amount": money_from_quote(proof["quote"], category="participation_fee"),
                                       "evidence": proof}
    if proof := _quote(text, r"(?:at (?:their|your|the artist.s) own expense|self-funded (?:programme|program|residency))", url):
        support["own_costs"] = {"stated": True, "amount": None, "evidence": proof}

    work = {
        key: {"value": metadata.get(field), "evidence": evidence.get(field)}
        for key, field in (
            ("genres", "eligible_genres"), ("format", "work_format"), ("duration", "work_duration"),
            ("performers", "performer_count"), ("technical", "technical_requirements"),
            ("premiere", "premiere_requirement"), ("touring", "touring_available"),
        )
    }
    work = {name: work.get(name, {"value": None, "evidence": None}) for name in MATCHING}
    qualifications = {name: {"value": None, "evidence": None} for name in QUALIFICATIONS}
    for name, pattern in {
        "video": r"(?:require(?:s|d)?|must (?:include|submit|provide))[^.!?;]{0,35}(?:video|showreel|recording)",
        "portfolio": r"(?:require(?:s|d)?|must (?:include|submit|provide))[^.!?;]{0,35}portfolio",
        "work_stage": r"(?:completed works only|works in development welcome|works.in.progress (?:are |may be )?(?:welcome|accepted))",
    }.items():
        if proof := _quote(text, pattern, url):
            work[name] = {"value": proof["quote"], "evidence": proof}
    documents = {None: (url, text), **secondary}
    for group, destination in (("support", support), ("work", work), ("qualifications", qualifications)):
        for name, rule in rules.get(group, {}).items():
            source = documents.get(rule.get("document"))
            if name not in destination or not source:
                continue
            proof = _quote(source[1], rule["pattern"], source[0])
            if proof:
                destination[name] = {**rule["value"], "evidence": proof}
    return {"support": support, "work": work, "qualifications": qualifications}
