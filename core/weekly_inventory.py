"""Apply source-verified weekly additions to the existing Office inventory."""

from contextlib import closing
from collections import Counter
import json
import os

from core.config import SQLITE_PATH
from core.global_audit import audit_rows
from core.global_stage import export_audit, staging_batch
from core.global_store import save_audit, stored_global
from core.inventory_adapter import PostgreSQLAdapter, SQLiteAdapter
from core.normalize import canonicalize_url, clean_text
from core.global_opportunity import ACTIVE


def verified_links(source_url, details):
    values = [source_url, details.get("official_url"), *(details.get("official_aliases") or [])]
    return {canonicalize_url(value) for value in values if isinstance(value, str) and value.startswith("https://")}


def _https_identity(value):
    """A missing or non-HTTPS route is not proof of identity."""
    if not isinstance(value, str) or not value.startswith("https://"):
        return ""
    return canonicalize_url(value)


def confirmed_eligibility(matching):
    proof = matching.get("eligibility_evidence") or {}
    return (matching.get("korea_eligibility") == "eligible"
            and isinstance(proof, dict) and bool(_https_identity(proof.get("url")))
            and bool(clean_text(proof.get("quote"))))


def row_matches_verified_candidate(row, item):
    """Do not promote an old SQLite row merely because its ID passed an audit.

    The export can choose another duplicate's route while preserving the
    incumbent ID; the audit also revalidates dates independently of SQLite.
    Hold rather than overwrite any row whose publish-critical fields disagree.
    """
    try:
        candidate = item["payload"]
        normalized = json.loads(row["normalized_json"])
        detail = normalized["global_details"]
        if (row["source"], row["external_id"]) != (item["source"], item["external_id"]):
            return False
        if any(normalized.get(key) != row[key] for key in ("source", "external_id", "title", "organization", "source_url")):
            return False
        if any(candidate.get(key) != item[key] for key in ("source", "external_id", "official_key")):
            return False
        if candidate["quality"]["official"] != "verified" or candidate["status"] not in ACTIVE:
            return False
        application = candidate["application"]
        # The local schema can represent a verified direct URL, not every
        # audit route type. Unknown, closed, portal-only and email-only
        # records must remain held for manual review.
        if application["status"] != "reachable" or detail.get("application_verified") is not True:
            return False
        official = _https_identity(candidate["official_url"])
        apply = _https_identity(application["url"])
        if not official or not apply or detail.get("official_verified") is not True:
            return False
        if any(_https_identity(value) != official for value in
               (detail.get("official_url"), normalized.get("original_publisher_url"), normalized.get("canonical_source_url"))):
            return False
        if any(_https_identity(value) != apply for value in
               (detail.get("application_url"), normalized.get("application_url"))):
            return False
        if detail.get("status") != candidate["status"]:
            return False
        # An absent optional field and an explicit null are equivalent; all
        # actual dates, boundary, flags and rolling information must agree.
        def populated(schedule):
            return {key: value for key, value in schedule.items() if value is not None}
        if populated(detail["schedule"]) != populated(candidate["schedule"]):
            return False
        if normalized.get("deadline") != candidate["schedule"].get("deadline_at"):
            return False
        for local, audited in (("title_original", "title"), ("organizer", "organizer"),
                               ("country", "country"), ("opportunity_type", "type")):
            if clean_text(detail.get(local)) != clean_text(candidate.get(audited)):
                return False
        eligibility = candidate["matching"]["korea_eligibility"]
        if not confirmed_eligibility(candidate["matching"]) or detail["eligibility"].get("korea_status") != eligibility:
            return False
        if detail.get("last_verified_date") != candidate.get("last_verified_date"):
            return False
        return True
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return False


def verified_inventory_row(row, payload, evidence):
    """Bind the exact audited identity and application route to the inserted row."""
    key = (row["source"], row["external_id"])
    normalized = json.loads(row["normalized_json"])
    if any((item.get("source"), item.get("external_id")) != key
           for item in (normalized, payload, evidence)):
        return None
    origin_keys = {(link["id"], link["external_id"]) for link in evidence["sources"]
                   if link["url"] == row["source_url"]}
    if origin_keys != {key}:
        return None
    application = payload["application"]
    official = payload["official_url"]
    if (application["status"] != "reachable" or not application.get("url")
            or evidence["official"] != {"status": "verified", "url": official}
            or evidence["application"] != application or evidence["schedule"] != payload["schedule"]
            or evidence["source_url"] != row["source_url"]
            or normalized.get("source_url") != row["source_url"]):
        return None
    matching = payload["matching"]
    if matching != evidence.get("matching") or not confirmed_eligibility(matching):
        return None
    details = normalized["global_details"]
    proof = matching["eligibility_evidence"]
    details["eligibility"].update(korea_evidence=proof["quote"], korea_evidence_url=proof["url"])
    schedule = payload["schedule"]
    details["sources"] = evidence["sources"]
    details.update(official_url=official, official_verified=True, application_url=application["url"],
                   application_verified=True, status=payload["status"], schedule=schedule,
                   evidence_url=official, last_verified_date=payload["last_verified_date"])
    details.setdefault("evidence", {})["schedule"] = payload["schedule_evidence"]
    normalized.update(original_publisher_url=official, canonical_source_url=canonicalize_url(official),
                      application_url=application["url"], deadline=schedule.get("deadline_at"))
    return normalized


def sync_weekly_inventory(outcomes, entries):
    from psycopg.types.json import Jsonb
    from scripts.stage_global_batch import batches

    sources = tuple(item["source"] for item in outcomes if item["outcome"] == "collected")
    if not sources:
        return {"inserted": 0, "verified": 0}
    audit = audit_rows(stored_global(sources), entries)
    save_audit(audit)
    candidates = staging_batch(export_audit(audit, active_only=True))
    evidence = {(r["source"], r["external_id"]): r for r in audit["records"]}
    plan = list(batches(candidates, 100))
    counts = Counter(verified=len(candidates), inserted=0, held=0, held_mismatch=0, preserved=0)
    review = []
    columns = ("source", "external_id", "title", "organization", "source_url", "normalized_json",
               "raw_json", "validation_errors", "first_seen_at", "last_seen_at")
    with closing(SQLiteAdapter(SQLITE_PATH).connect(read_only=True)) as local, PostgreSQLAdapter(os.environ["DATABASE_URL"]).raw() as db:
        db.execute("SET LOCAL lock_timeout='10s'")
        db.execute("LOCK TABLE opportunity_inventory.opportunities IN SHARE ROW EXCLUSIVE MODE")
        registered = {row[0] for row in db.execute("SELECT source FROM opportunity_inventory.source_registry")}
        existing, links = {}, set()
        for src, key, url, details in db.execute(
            "SELECT source,external_id,source_url,normalized_json->'global_details' FROM opportunity_inventory.opportunities"
        ):
            existing[(src, key)] = details
            if details:
                links.update(verified_links(url, details))
        for _, batch in plan:
            for item in batch:
                key = (item["source"], item["external_id"])
                payload = item["payload"]
                reasons = []
                if not confirmed_eligibility(payload["matching"]):
                    reasons.append("unconfirmed_eligibility")
                if key in existing:
                    stored = existing[key] or {}
                    if stored.get("official_url") != payload["official_url"]:
                        reasons.append("official_url")
                    application = payload["application"]
                    if (stored.get("application_url") != application.get("url") or
                            stored.get("application_verified") != (application["status"] == "reachable")):
                        reasons.append("application")
                    if any((stored.get("schedule") or {}).get(k) != payload["schedule"].get(k)
                           for k in ("deadline_date", "deadline_at")):
                        reasons.append("deadline")
                    if (stored.get("eligibility") or {}).get("korea_status") != payload["matching"]["korea_eligibility"]:
                        reasons.append("eligibility")
                if reasons:
                    review.append({"source": key[0], "external_id": key[1], "reasons": reasons})
                row = local.execute("SELECT * FROM opportunities WHERE source=? AND external_id=?", key).fetchone()
                if not row or key[0] not in registered or json.loads(row["validation_errors"]):
                    counts["held"] += 1
                    continue
                if key in existing:
                    counts["preserved"] += 1
                    continue
                if not row_matches_verified_candidate(row, item):
                    counts["held"] += 1
                    counts["held_mismatch"] += 1
                    continue
                normalized = verified_inventory_row(row, item["payload"], evidence[key])
                if normalized is None:
                    counts["held"] += 1
                    counts["held_mismatch"] += 1
                    continue
                aliases = verified_links(row["source_url"], json.loads(row["normalized_json"])["global_details"])
                if not aliases or links.intersection(aliases):
                    counts["preserved"] += 1
                    continue
                values = [Jsonb(json.loads(row[k])) if k in ("normalized_json","raw_json","validation_errors") else row[k] for k in columns]
                values[columns.index("normalized_json")] = Jsonb(normalized)
                db.execute("INSERT INTO opportunity_inventory.opportunities (" + ",".join(columns) +
                           ") VALUES (" + ",".join(["%s"] * len(columns)) + ")", values)
                existing[key] = normalized["global_details"]
                links.update(aliases)
                counts["inserted"] += 1
    return {**counts, "review_required": review}
