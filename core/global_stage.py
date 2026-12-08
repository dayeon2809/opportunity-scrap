"""Produce a versioned export and a local-only Supabase staging plan."""

from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256

from core.global_dates import KST, lifecycle
from core.global_dedupe import edition_key
from core.global_opportunity import ACTIVE
from core.global_readiness import quality
from core.normalize import canonicalize_url


def _official_key(record):
    url = canonicalize_url(record.get("official_identity") or record["official"]["url"])
    years, editions = edition_key(record["title"])
    # A page can be reused annually. Deduplication should not depend on a deadline extension.
    schedule = record["schedule"] or {}
    year = (schedule.get("program_start_date") or schedule.get("deadline_date") or "")[:4]
    edition = record.get("official_edition") or ":".join((*years, *editions)) or year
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
        official_key = _official_key(row)
        candidate = {
            "source": row["source"], "external_id": row["external_id"], "title": row["title"],
            "organizer": row["organizer"], "type": row["type"], "country": row["country"],
            "official_url": row["official"]["url"], "status": status,
            "application": row["application"], "schedule": row["schedule"],
            "scope": "international", "title_ko": row.get("title_ko") or "unknown",
            "summary_ko": row.get("summary_ko") or "unknown", "city": row.get("city") or "unknown",
            "region": row.get("region") or "unknown", "genres": row.get("genres"),
            "last_verified_date": row.get("last_verified_date") or (
                datetime.fromisoformat(report["checked_at"]).astimezone(KST).date().isoformat()
            ),
            "schedule_evidence": row.get("schedule_evidence", {}), "matching": row["matching"],
            **{field: row[field] for field in ("readiness", "closure_evidence") if field in row},
        }
        previous = selected.get(official_key)
        if previous is None:
            selected[official_key] = candidate
            continue
        # Keep the incumbent key and the most usable application route across duplicate records.
        if previous["application"]["status"] != "reachable" and candidate["application"]["status"] == "reachable":
            candidate.update(source=previous["source"], external_id=previous["external_id"])
            selected[official_key] = candidate
        # If verified copies disagree about whether applications are open, hold the merged record.
        if previous["status"] != status and not {previous["status"], status} <= ACTIVE:
            selected[official_key]["status"] = "unknown"
    return {"schema_version": 1, "checked_at": report["checked_at"], "as_of": now.isoformat(),
            "records": [{"official_key": key, **item, "quality": quality(item)} for key, item in selected.items()
                        if not active_only or item["status"] in ACTIVE]}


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
        if previous and datetime.fromisoformat(previous["validated_at"]) >= datetime.fromisoformat(incoming["validated_at"]):
            outcome = "unchanged" if previous["payload"] == item else "stale"
        elif collision is not None and collision != key:
            outcome = "conflict"
        elif previous is None:
            outcome = "insert"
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
