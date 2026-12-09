"""Aggregate verified records and compare consecutive local audits."""

from collections import Counter
from datetime import datetime
from decimal import Decimal

from core.global_opportunity import ACTIVE
from core.global_stage import export_audit


def _has_amount(value):
    if not value:
        return False
    options = value.get("options", [value])
    return any(item["kind"] not in {"prize", "application_fee"} and Decimal(item["amount"]) > 0 for item in options)


def active_summary(records):
    benefit_fields = ("airfare_support", "travel_support", "accommodation_support", "performance_fee", "production_support")
    return {
        "count": len(records),
        "by_region": dict(Counter(item.get("region") or "unknown" for item in records)),
        "korea_eligibility": dict(Counter(item["matching"]["korea_eligibility"] for item in records)),
        "work_submissions": sum("work" in (item["matching"]["application_units"] or []) for item in records),
        "economic_support": sum(
            any(item["matching"].get(field) is True for field in benefit_fields)
            or any(item.get("readiness", {}).get("support", {}).get(field, {}).get("stated") is True
                   for field in ("performance_fee", "airfare", "local_transport", "accommodation", "meals", "production", "creative_grant"))
            or any(_has_amount(item["matching"].get(field))
                   for field in ("funding_amount", "performance_fee_amount", "production_budget"))
            for item in records
        ),
        "support": {field: sum(item["matching"].get(field) is True for item in records) for field in benefit_fields},
        "application_status": dict(Counter(item["application"]["status"] for item in records)),
        "korean_localizations": sum(item.get("title_ko") not in {None, "unknown"}
                                    and item.get("summary_ko") not in {None, "unknown"} for item in records),
    }


def audit_changes(before, after):
    def verified(audit):
        exported = export_audit(audit, now=datetime.fromisoformat(audit["checked_at"]))
        raw = {(item["source"], item["external_id"]): item for item in audit["records"]}
        return {
            item["official_key"]: (
                item,
                raw[(item["source"], item["external_id"])].get("content_hash"),
            )
            for item in exported["records"]
        }

    if not before:
        return None
    old, new = verified(before), verified(after)
    changes = []
    for key in sorted(old.keys() | new.keys()):
        if key not in new:
            fields = ["verification_lost"]
        elif key not in old:
            fields = ["newly_verified"]
        else:
            current, current_hash = new[key]
            previous, previous_hash = old[key]
            fields = [field for field in ("status", "schedule", "application", "matching")
                      if current[field] != previous[field]]
            if previous_hash and current_hash and previous_hash != current_hash:
                fields.append("official_content")
        if fields:
            changes.append({"official_key": key, "fields": fields})
    return changes


def audit_events(before, after, changes):
    def by_key(audit):
        if not audit:
            return {}
        return {row["official_key"]: row for row in export_audit(
            audit, now=datetime.fromisoformat(audit["checked_at"]),
        )["records"]}

    old, current = by_key(before), by_key(after)
    opened = [record for key, record in current.items()
              if record["status"] in ACTIVE and key not in old]
    gone = {row["official"]["url"] for row in after["records"]
            if any(issue.get("stage") == "official" and "HTTP 410 " in issue.get("reason", "")
                   for issue in row.get("issues", []))}
    return {
        "new_active": len(opened),
        "new_korea_eligible": sum(item["matching"]["korea_eligibility"] == "eligible" for item in opened),
        "changed": sum(not ({"verification_lost", "newly_verified"} & set(item["fields"])) for item in changes or []),
        "closed": sum(row["status"] == "closed" and old.get(key, {}).get("status") in ACTIVE
                      for key, row in current.items()),
        "cancelled": sum(row["status"] == "cancelled" and old.get(key, {}).get("status") in ACTIVE
                         for key, row in current.items()),
        "removed_http_410": sum(key not in current and row["official_url"] in gone for key, row in old.items()),
        "verification_lost": sum("verification_lost" in item["fields"] for item in changes or []),
        "active_needs_review": sum(row["status"] in ACTIVE and row["quality"]["grade"] in {"B", "C"}
                                   for row in current.values()),
        "quality_grades": dict(Counter(row["quality"]["grade"] for row in current.values())),
    }
