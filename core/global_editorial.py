"""Read projections for editorial review. Never change the inventory or approval status."""

import json
from hashlib import sha256

from core.global_stage import export_audit


def editorial_records(audit, approved, *, now=None):
    """Official verification and service approval are separate facts."""
    export = export_audit(audit, active_only=True, now=now)
    records = []
    for row in export["records"]:
        metadata = approved.get(row["official_key"], {})
        # Keep verification dates outside the content version so rechecking does not invalidate unchanged facts.
        stable = {key: value for key, value in row.items() if key != "last_verified_date"}
        version = sha256(json.dumps(stable, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        records.append({
            **row, "id": str(metadata.get("id") or row["official_key"]), "record_version": version,
            "source_verified": row["quality"]["official"] == "verified",
            "publication_status": metadata.get("publication_status", "draft"),
            "review_status": metadata.get("review_status", "needs_review"),
            "is_verified": metadata.get("is_verified") is True,
            "verified_at": export["checked_at"],
        })
    return {**export, "records": records}
