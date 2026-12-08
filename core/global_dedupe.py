import re
from collections import defaultdict
from difflib import SequenceMatcher

from core.normalize import canonicalize_url, normalize_organization, normalize_title

YEAR = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
EDITION = re.compile(r"\b(\d+)(?:st|nd|rd|th|e|ème)?\s+(?:edition|edici[oó]n|édition)\b", re.I)


def edition_key(title):
    return tuple(YEAR.findall(title)), tuple(EDITION.findall(title))


def _compatible(left, right):
    a, b = left["global_details"], right["global_details"]
    left_years, left_editions = edition_key(a["title_original"])
    right_years, right_editions = edition_key(b["title_original"])
    for first, second in ((left_years, right_years), (left_editions, right_editions),
                          (a.get("edition"), b.get("edition"))):
        if first and second and first != second:
            return False
    for key in ("program_start_date", "program_end_date"):
        x, y = a["schedule"].get(key), b["schedule"].get(key)
        if x and y and x != y:
            return False
    return True


def _titles(details):
    return {normalize_title(title) for title in (details.get("title_ko"), details["title_original"]) if title}


def _same_call(left, right):
    if not _compatible(left, right):
        return False
    a, b = left["global_details"], right["global_details"]
    if _official_urls(a) & _official_urls(b):
        # An evergreen page can point to the next calendar year's round.
        old, new = a["schedule"].get("deadline_date"), b["schedule"].get("deadline_date")
        if old and new and old[:4] != new[:4]:
            return False
        return True
    organizer = normalize_organization(a.get("organizer"))
    if not organizer or organizer != normalize_organization(b.get("organizer")):
        return False
    deadline = a["schedule"].get("deadline_date")
    if not deadline or deadline != b["schedule"].get("deadline_date"):
        return False
    return any(
        min(len(x), len(y)) >= 10 and SequenceMatcher(None, x, y).ratio() >= 0.9
        for x in _titles(a) for y in _titles(b)
    )


def _official_urls(details):
    urls = [details.get("official_url"), *details.get("official_aliases", [])]
    return {canonicalize_url(url) for url in urls if url}


def _lookup_keys(row):
    details = row["global_details"]
    for url in _official_urls(details):
        yield "url", url
    organizer = normalize_organization(details.get("organizer"))
    deadline = details["schedule"].get("deadline_date")
    if organizer and deadline:
        yield "org", organizer, deadline


def representatives(rows):
    lookup = defaultdict(set)
    groups = []
    for row in sorted(rows, key=lambda item: (
        item["first_seen_at"], not item["global_details"]["is_official_source"], item["source"], item["external_id"],
    )):
        keys = list(_lookup_keys(row))
        candidates = set().union(*(lookup[key] for key in keys))
        match = next((idx for idx in sorted(candidates) if all(_same_call(previous, row) for previous in groups[idx])), None)
        if match is None:
            match = len(groups)
            groups.append([])
        groups[match].append(row)
        for key in keys:
            lookup[key].add(match)

    output = []
    for group in groups:
        identity = group[0]
        chosen = max(group, key=lambda row: (
            row["global_details"]["is_official_source"], bool(row["global_details"]["official_url"]),
            row["last_seen_at"], row["global_details"]["application_verified"],
        ))
        details = dict(chosen["global_details"])
        details["sources"] = sorted(
            ({"id": row["source"], "external_id": row["external_id"], "url": row["source_url"]} for row in group),
            key=lambda link: (link["id"], link["external_id"]),
        )
        output.append({**chosen, "source": identity["source"], "external_id": identity["external_id"],
                       "global_details": details})
    return output
