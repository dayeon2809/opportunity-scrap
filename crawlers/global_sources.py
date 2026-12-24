import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from pypdf import PdfReader

from core.normalize import canonicalize_url, clean_text
from crawlers.public_http import CrawlError, public_url, site

REGISTRY = Path(__file__).resolve().parents[1] / "config" / "global_sources.json"
BODY = "main, [role=main], article, #content, #main, #contents, .main-content"
APPLY = re.compile(
    r"^(?:apply(?: now| here| online| for this .+)?|application form|submit(?: your application| now)?"
    r"|online application(?: portal)?|apply via .+|apply to .+|submit your eoi(?: through .+)?|application tool|download (?:the )?application form|jetzt bewerben|bewerbungsformular"
    r"|postuler|candidater|formulaire de candidature|応募する|応募フォーム|申請表|立即報名"
    r"|formulario de (?:solicitud|inscripción)|inscreva-se)(?:\s*[!→»›])?$", re.I,
)
OFFICIAL = re.compile(
    r"(?:official (?:website|call|source)|original (?:call|source)|source website"
    r"|more (?:information|details)|read more|full (?:call|details)|visit (?:the )?(?:website|organiser)"
    r"|view original|view opportunity|more info|go to (?:the )?opportunity|official site)", re.I,
)
CALL_WORDS = re.compile(
    r"open call|call for |call to |apply\b|applications?\b|deadline\b|residenc|audition|funding|"
    r"ausgeschrieben|bewerbung|candidature|convocat[oó]ria|inscriç|募集|公募|申請|徵件|"
    r"application|selection of|pitch new works",
    re.I,
)
EMPTY_DEFAULT = r"(?:there are (?:currently )?no (?:open|active|current) (?:calls|opportunities)|no results (?:found|available))"


@dataclass
class CrawlResult:
    records: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    discovered: int = 0
    empty_confirmed: bool = False


def registry():
    entries = json.loads(REGISTRY.read_text(encoding="utf-8"))
    indexed = {entry["id"]: entry for entry in entries}
    if len(indexed) != len(entries):
        raise ValueError("Duplicate global source IDs")
    return indexed


def _soup(document):
    soup = BeautifulSoup(document.content, "html.parser", from_encoding=_charset(document.content_type))
    for node in soup.select("script, style, noscript, template, nav, body > header, footer, [hidden]"):
        node.decompose()
    return soup


def _charset(content_type):
    match = re.search(r"charset\s*=\s*([\w-]+)", content_type, re.I)
    return match.group(1) if match else None


def _link_candidates(body, base, pattern, selector="a[href]", external=False):
    links = {}
    for anchor in body.select(selector):
        label = clean_text(anchor.get_text(" ", strip=True) or anchor.get("aria-label"))
        url = public_url(anchor.get("href"), base)
        if url and canonicalize_url(url) != canonicalize_url(base) and (external or site(url) == site(base)):
            if not pattern or pattern.search(label):
                links.setdefault(url, label)
    return links


def _verified(http, url, errors, kind):
    if not url:
        return None
    try:
        page = http.get(url)
        if page.content.startswith(b"%PDF"):
            return page
        if re.search(r"/(?:login|signin|sign-in|user/login|accounts/login)(?:/|$)", urlsplit(page.url).path, re.I):
            raise CrawlError("redirect to sign-in")
        if not page.content.strip():
            raise CrawlError("empty response")
        return page
    except Exception as error:
        errors.append({"url": url, "stage": kind, "reason": str(error)})
        return None


def _html_record(document, entry, hint):
    soup = _soup(document)
    body = soup.select_one(entry.get("body_selector", BODY)) or soup.body or soup
    title_node = soup.select_one(entry.get("title_selector", "h1"))
    title = clean_text(entry.get("title") or (title_node.get_text(" ", strip=True) if title_node else hint))
    og_title = soup.select_one('meta[property="og:title"][content]')
    if not title and og_title:
        title = clean_text(og_title["content"])
    if not title and soup.title:
        title = clean_text(soup.title.get_text(" ", strip=True))
    lines = list(dict.fromkeys(
        line for part in body.get_text("\n", strip=True).splitlines() if (line := clean_text(part))
    ))
    text = "\n".join(lines)[:18_000]
    if not title or len(text) < 75 or not CALL_WORDS.search(title + "\n" + text):
        raise CrawlError("opportunity content missing or changed")
    if re.search(r"^(?:access denied|just a moment|verify (?:you are|that you are)|page not found|sorry\s*!?)$", title, re.I):
        raise CrawlError("access or error page")
    language = (soup.html.get("lang") or "").split("-")[0] if soup.html else None
    image = soup.select_one('meta[property="og:image"][content]')
    apply_pattern = re.compile(entry["application_label"], re.I) if entry.get("application_label") else APPLY
    selector = entry.get("application_selector", "a[href]")
    applications = _link_candidates(body, document.url, None if entry.get("application_selector") else apply_pattern, selector, True)
    officials = _link_candidates(body, document.url, OFFICIAL, entry.get("official_selector", "a[href]"), True)
    officials = {url: label for url, label in officials.items() if site(url) != site(document.url)}
    return dict(title=title, text=text, language=language or None,
                thumbnail_url=public_url(image["content"], document.url) if image else None,
                applications=applications, officials=officials)


def _pdf_record(document, entry, hint):
    pdf = PdfReader(io.BytesIO(document.content), strict=False)
    if pdf.is_encrypted or len(pdf.pages) > 35:
        raise CrawlError("unsupported PDF encryption or page count")
    text = "\n".join((page.extract_text() or "") for page in pdf.pages).strip()[:18_000]
    if len(text) < 75 or not CALL_WORDS.search(text):
        raise CrawlError("PDF is missing opportunity text")
    applications = {}
    for match in re.finditer(r"https?://[^\s<>]+", text):
        url = public_url(match.group().rstrip(").,;"))
        if url and re.search(r"(?:form|apply|application|submittable|zfrmz)", url, re.I) and url != document.url:
            applications[url] = "PDF application link"
    for page in pdf.pages:
        for reference in page.get("/Annots") or []:
            annotation = reference.get_object()
            action = annotation.get("/A")
            if action and action.get("/S") == "/URI":
                url = public_url(action.get("/URI"))
                if url and re.search(r"(?:form|apply|application|submittable|zfrmz)", url, re.I) and url != document.url:
                    applications[url] = "PDF application link"
    return dict(title=entry.get("title") or hint or clean_text(text.splitlines()[0]), text=text,
                language=entry.get("language"), thumbnail_url=None, applications=applications, officials={})


def _scope(text, pattern):
    if pattern and (match := re.search(pattern, clean_text(text), re.I)):
        return match.group()
    return None


def _record(http, document, entry, hint, errors):
    parse = _pdf_record if document.content.startswith(b"%PDF") else _html_record
    data = parse(document, entry, hint)
    official_url = document.url if entry.get("official", True) else None
    application_url = None
    application_verified = False
    evidence_url = document.url
    official_source = None
    if not official_url:
        for url in list(data["officials"])[:1]:
            official = _verified(http, url, errors, "official")
            if (official and urlsplit(official.url).path.strip("/") and site(official.url) != site(document.url)
                    and not re.search(r"(?:forms?\.|/forms?/|jotform\.|slideroom\.|submittable\.)", official.url, re.I)):
                try:
                    parser = _pdf_record if official.content.startswith(b"%PDF") else _html_record
                    official_source = parser(official, {"language": None}, "")
                except Exception as error:
                    errors.append({"url": official.url, "stage": "official", "reason": str(error)})
                else:
                    official_url = official.url
                    evidence_url = official_url
    application_candidates = (official_source or data)["applications"]
    if application_candidates:
        application_url = next(iter(application_candidates))
        application = _verified(http, application_url, errors, "application")
        if application:
            application_url = application.url
            application_verified = True
    opening = official_source or data
    identity_url = entry.get("previous_detail_url") if entry.get("method") == "html_detail" else None
    stable_url = canonicalize_url(identity_url or document.url)
    external_id = hashlib.sha256(stable_url.encode()).hexdigest()[:32]
    return {
        "source": entry["id"], "external_id": external_id, "source_url": document.url,
        "official_url": official_url, "official_aliases": entry.get("official_aliases", []),
        "is_official_source": entry.get("official", True),
        "application_url": application_url, "application_verified": application_verified,
        "title": opening["title"], "listing_title": data["title"],
        "evidence_url": evidence_url, "language": opening["language"], "thumbnail_url": opening["thumbnail_url"],
        "organization": entry["name"] if entry.get("official", True) else None,
        "country": entry.get("host_country"), "city": entry.get("city"),
        "region": entry.get("host_region", entry.get("region") if entry.get("host_country") else None),
        "default_type": entry.get("default_type"), "rolling_pattern": entry.get("rolling_pattern"),
        "eligibility_text": _scope(opening["text"], entry.get("eligibility_section")),
        "text": _scope(opening["text"], entry.get("record_section")) or opening["text"],
    }


def crawl(entry, http, max_pages, max_items):
    result = CrawlResult()
    url = entry["url"]
    pattern = re.compile(entry.get("empty_pattern", EMPTY_DEFAULT), re.I)
    if entry["method"] in {"html_detail", "pdf"}:
        document = http.get(url)
        if entry.get("empty_pattern") and pattern.search(clean_text(_soup(document).get_text(" ", strip=True))):
            result.empty_confirmed = True
            return result
        result.discovered = 1
        result.records.append(_record(http, document, entry, "", result.errors))
        return result

    path_pattern = re.compile(entry["detail_path"])
    exclude = re.compile(entry["exclude_path"]) if entry.get("exclude_path") else None
    found, seen = {}, set()
    for _ in range(max_pages):
        if url in seen:
            break
        seen.add(url)
        document = http.get(url)
        soup = _soup(document)
        for item, title in _link_candidates(
            soup, document.url, None, entry.get("detail_links", "a[href]"),
        ).items():
            path = urlsplit(item).path
            if path_pattern.search(path) and not (exclude and exclude.search(path)):
                found.setdefault(item, title)
        if not found and pattern.search(clean_text(soup.get_text(" ", strip=True))):
            result.empty_confirmed = True
        next_node = soup.select_one(entry.get("next_links", 'a[rel~="next"], .pager__item--next a, .pagination .next a'))
        next_url = public_url(next_node.get("href"), document.url) if next_node else None
        if len(found) >= max_items or not next_url or site(next_url) != site(document.url):
            break
        url = next_url
    if not found and not result.empty_confirmed:
        raise CrawlError("listing selectors found zero items and no explicit empty-state marker")
    result.discovered = len(found)
    for url, title in list(found.items())[:max_items]:
        try:
            result.records.append(_record(http, http.get(url), entry, title, result.errors))
        except Exception as error:
            result.errors.append({"url": url, "stage": "detail", "reason": str(error)})
    return result
