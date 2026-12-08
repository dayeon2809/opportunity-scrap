"""Aggregate verified records and compare consecutive local audits."""

from collections import Counter
from datetime import datetime
from decimal import Decimal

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
