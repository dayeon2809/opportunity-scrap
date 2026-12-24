from datetime import datetime, timezone

from core.config import SUPABASE_SERVICE_ROLE_KEY, SUPABASE_TABLE, SUPABASE_URL

MUTABLE_COLUMNS = (
    "source_url", "canonical_source_url", "original_publisher_url", "title", "normalized_title",
    "organization", "normalized_organization", "opportunity_type", "target_audience", "art_genres",
    "region", "summary", "description", "application_method", "application_url", "contact",
    "thumbnail_url", "published_at", "application_start_at", "deadline", "raw_data",
)


def _payload(row: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    return {
        **{key: row.get(key) for key in MUTABLE_COLUMNS},
        "source": row["source"],
        "external_id": row["external_id"],
        "ingestion_type": "scraped",
        "publication_status": "draft",
        "review_status": "needs_review",
        "is_verified": False,
        "is_featured": False,
        "last_scraped_at": now,
    }


def _comparable(key, value):
    if key == "raw_data" and value:
        return {name: item for name, item in value.items() if name != "scraped_at"}
    if key in {"published_at", "application_start_at", "deadline"} and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            pass
    return value


def _existing_rows(client, rows, columns):
    ids_by_source = {}
    for row in rows:
        ids_by_source.setdefault(row["source"], []).append(row["external_id"])
    existing = {}
    select = ",".join(("source", "external_id", "last_scraped_at", *columns))
    for source, ids in ids_by_source.items():
        for offset in range(0, len(ids), 75):
            records = (client.table(SUPABASE_TABLE).select(select)
                       .eq("source", source).in_("external_id", ids[offset:offset + 75]).execute().data or [])
            existing.update({(row["source"], row["external_id"]): row for row in records})
    return existing


def sync_rows(rows: list[dict], dry_run=True, *, inactive=(), insert_only=False) -> dict:
    if any("global_details" in row for row in rows):
        raise ValueError("Global opportunities must use the staging batch contract.")
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return {"configured": False, "dry_run": dry_run, "new": len(rows), "updated": 0, "unchanged": 0}
    if not rows and not inactive:
        return {"configured": True, "dry_run": dry_run, "new": 0, "updated": 0, "unchanged": 0}
    from supabase import create_client

    client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    if insert_only:
        existing = _existing_rows(client, rows, ())
        new_rows = [_payload(row) for row in rows if (row["source"], row["external_id"]) not in existing]
        inserted = len(new_rows)
        if not dry_run:
            inserted = 0
            for offset in range(0, len(new_rows), 100):
                result = client.table(SUPABASE_TABLE).upsert(
                    new_rows[offset:offset + 100], on_conflict="source,external_id", ignore_duplicates=True
                ).execute()
                inserted += len(result.data)
        return {"configured": True, "dry_run": dry_run, "new": inserted, "updated": 0,
                "unchanged": len(rows) - inserted, "conflicts": 0}
    columns = MUTABLE_COLUMNS
    existing = _existing_rows(client, [*rows, *inactive], columns)
    new_rows, updates, unchanged = [], [], 0
    for row in rows:
        payload = _payload(row)
        current = existing.get((row["source"], row["external_id"]))
        if current is None:
            new_rows.append(payload)
            continue
        changed = {
            key: payload[key] for key in columns
            if _comparable(key, payload.get(key)) != _comparable(key, current.get(key))
        }
        if changed:
            changed["last_scraped_at"] = payload["last_scraped_at"]
            updates.append((row["source"], row["external_id"], current.get("last_scraped_at"), changed))
        else:
            unchanged += 1
    for row in inactive:
        current = existing.get((row["source"], row["external_id"]))
        if current is None:
            continue
        prior = current.get("raw_data") or {}
        state = row["raw_data"]["application_status"]
        if prior.get("application_status") != state:
            updates.append((row["source"], row["external_id"], current.get("last_scraped_at"), {
                "raw_data": {**prior, "application_status": state},
                "last_scraped_at": datetime.now(timezone.utc).isoformat(),
            }))
    conflicts = 0
    if not dry_run:
        for offset in range(0, len(new_rows), 100):
            client.table(SUPABASE_TABLE).insert(new_rows[offset:offset + 100]).execute()
        for source, external_id, previous, changes in updates:
            query = client.table(SUPABASE_TABLE).update(changes).eq("source", source).eq("external_id", external_id)
            query = query.eq("last_scraped_at", previous) if previous else query.is_("last_scraped_at", "null")
            if not query.execute().data:
                conflicts += 1
    return {"configured": True, "dry_run": dry_run, "new": len(new_rows), "updated": len(updates), "unchanged": unchanged, "conflicts": conflicts}
