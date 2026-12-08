"""Produce a versioned export and a local-only Supabase staging plan."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

from core.global_dates import lifecycle
from core.global_dedupe import edition_key
from core.global_opportunity import ACTIVE
from core.normalize import canonicalize_url


def _official_key(record):
    url = canonicalize_url(record["official"]["url"])
    years, editions = edition_key(record["title"])
    # A page can be reused annually. Deduplication should not depend on a deadline extension.
    schedule = record["schedule"] or {}
    year = (schedule.get("program_start_date") or schedule.get("deadline_date") or "")[:4]
    edition = ":".join((*years, *editions)) or year
    return sha256(f"{url}\n{edition}".encode()).hexdigest()


def _current_status(item, now):
    if item["status"] not in ACTIVE | {"upcoming"} or not item["schedule"]:
        return item["status"]
    schedule = item["schedule"]
    if schedule.get("deadline_at") and datetime.fromisoformat(schedule["deadline_at"]) <= now:
        return "closed"
    # An explicitly documented midnight boundary is checked against its stored instant.
    if schedule.get("deadline_boundary") and schedule.get("deadline_at") and item["status"] in ACTIVE:
        return item["status"]
    return lifecycle(schedule, now=now, cancelled=schedule.get("cancelled"),
                     explicitly_closed=schedule.get("closed"))


def export_audit(report, *, active_only=False, now=None):
    now = now or datetime.now(timezone.utc)
    selected = {}
    for row in report["records"]:
        if row["official"]["status"] != "verified":
            continue
        status = _current_status(row, now)
        if active_only and status not in ACTIVE:
            continue
        official_key = _official_key(row)
        candidate = {
            "source": row["source"], "external_id": row["external_id"], "title": row["title"],
            "organizer": row["organizer"], "type": row["type"], "country": row["country"],
            "official_url": row["official"]["url"], "status": status,
            "application": row["application"], "schedule": row["schedule"],
            "schedule_evidence": row.get("schedule_evidence", {}), "matching": row["matching"],
        }
        # Prefer the record that exposes a usable, independently checked application route.
        if official_key not in selected or (
            selected[official_key]["application"]["status"] != "reachable"
            and candidate["application"]["status"] == "reachable"
        ):
            if official_key in selected:
                identity = selected[official_key]
                candidate.update(source=identity["source"], external_id=identity["external_id"])
            selected[official_key] = candidate
    return {"schema_version": 1, "checked_at": report["checked_at"], "as_of": now.isoformat(),
            "records": [{"official_key": key, **item} for key, item in selected.items()]}


def staging_batch(export):
    return [{"source": item["source"], "external_id": item["external_id"], "official_key": item["official_key"],
             "validated_at": export["checked_at"], "payload": item} for item in export["records"]]


def staging_plan(export, *, existing=None):
    existing = existing or []
    by_key = {(item["source"], item["external_id"]): item for item in existing}
    by_official = {item["official_key"]: (item["source"], item["external_id"]) for item in existing}
    operations = []
    for incoming in staging_batch(export):
        item = incoming["payload"]
        key = (incoming["source"], incoming["external_id"])
        collision = by_official.get(incoming["official_key"])
        previous = by_key.get(key)
        if collision is not None and collision != key:
            outcome = "conflict"
        elif previous is None:
            outcome = "insert"
        elif datetime.fromisoformat(previous["validated_at"]) >= datetime.fromisoformat(incoming["validated_at"]):
            outcome = "unchanged" if previous["payload"] == item else "stale"
        else:
            outcome = "refresh" if previous["payload"] == item else "update"
        operations.append({"operation": outcome, "source": key[0], "external_id": key[1]})
        if outcome in {"insert", "update", "refresh"}:
            by_key[key] = incoming
            if previous and previous["official_key"] != item["official_key"]:
                by_official.pop(previous["official_key"], None)
            by_official[item["official_key"]] = key
    return {"mode": "offline_dry_run", "target": "global_opportunity_staging",
            "operations": operations, "counts": dict(Counter(item["operation"] for item in operations))}
