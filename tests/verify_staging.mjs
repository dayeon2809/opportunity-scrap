import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { PGlite } = require("@electric-sql/pglite");
const { pgcrypto } = require("@electric-sql/pglite/contrib/pgcrypto");
const legacyMigration = process.argv[2];
if (!legacyMigration) {
  throw new Error("Pass the checked POPOK legacy migration path as the first argument.");
}

const db = new PGlite({ extensions: { pgcrypto } });
try {
  await db.exec("CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role BYPASSRLS;");
  await db.exec(readFileSync(legacyMigration, "utf8"));
  await db.exec(`
    INSERT INTO public.opportunities (
      source, external_id, source_url, canonical_source_url, ingestion_type, title, normalized_title,
      organization, normalized_organization, opportunity_type, publication_status, review_status, is_verified
    ) VALUES ('artnuri', 'fixture-1', 'https://example.test/1', 'https://example.test/1', 'scraped',
              'Domestic fixture', 'domesticfixture', 'Organizer', 'organizer', 'grant', 'published', 'approved', true);
  `);
  const legacyBefore = (await db.query("SELECT * FROM public.opportunities")).rows;
  await assert.rejects(
    db.exec("UPDATE public.opportunities SET source = 'prisma' WHERE external_id = 'fixture-1'"),
    /check constraint/,
  );

  const migration = readFileSync(
    new URL("../supabase/migrations/202612080001_global_opportunity_staging.sql", import.meta.url), "utf8",
  );
  await db.exec(migration);
  await db.exec(migration);
  const makeRow = (source, externalId, officialKey, day, title) => ({
    source, external_id: externalId, official_key: officialKey, validated_at: `2026-12-${day}T01:00:00+09:00`,
    payload: { source, external_id: externalId, official_key: officialKey, title },
  });
  const run = async (batch) => (await db.query(
    "SELECT * FROM public.upsert_global_opportunity_staging($1::jsonb)", [JSON.stringify(batch)],
  )).rows;

  await db.exec("SET ROLE anon");
  await assert.rejects(db.query("SELECT * FROM public.global_opportunity_staging"), /permission denied/);
  await assert.rejects(run([]), /permission denied/);
  await db.exec("RESET ROLE; SET ROLE service_role;");
  const first = makeRow("prisma", "fixture-1", "a".repeat(64), "08", "Original");
  assert.equal((await run([first])).length, 1);
  assert.deepEqual(await run([first]), []);
  await db.exec("UPDATE public.global_opportunity_staging SET review_status = 'approved' WHERE source = 'prisma'");
  const refreshed = makeRow("prisma", "fixture-1", "a".repeat(64), "10", "Original");
  assert.equal((await run([refreshed])).length, 1);
  assert.deepEqual(await run([makeRow("prisma", "fixture-1", "a".repeat(64), "09", "Stale")]), []);
  const newest = makeRow("prisma", "fixture-1", "a".repeat(64), "11", "Updated");
  assert.equal((await run([newest])).length, 1);
  assert.deepEqual(
    (await db.query("SELECT payload ->> 'title' AS title, review_status FROM public.global_opportunity_staging")).rows,
    [{ title: "Updated", review_status: "approved" }],
  );
  const newRow = makeRow("sado", "fixture-2", "b".repeat(64), "11", "New");
  const duplicate = makeRow("other", "fixture-3", "a".repeat(64), "11", "Collision");
  await assert.rejects(run([newRow, duplicate]), /unique constraint/);
  assert.equal((await db.query("SELECT count(*)::int AS count FROM public.global_opportunity_staging")).rows[0].count, 1);
  await assert.rejects(run([{ ...newRow, payload: { ...newRow.payload, external_id: "incorrect" } }]), /check constraint/);
  const auditedBatch = process.argv[3] && JSON.parse(readFileSync(process.argv[3], "utf8"));
  if (auditedBatch) {
    assert.equal((await run(auditedBatch)).length, auditedBatch.length);
    assert.deepEqual(await run(auditedBatch), []);
    console.log(`PASS ${auditedBatch.length} audited payloads and an idempotent batch retry.`);
  }
  await db.exec("RESET ROLE");
  assert.deepEqual((await db.query("SELECT * FROM public.opportunities")).rows, legacyBefore);
  console.log("PASS POPOK source constraint, additive migration x2, privileges, insert, retry, freshness, review protection, duplicate rollback, legacy preservation.");
} finally {
  await db.close();
}
