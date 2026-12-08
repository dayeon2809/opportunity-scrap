begin;

alter table public.global_opportunity_staging
  add column if not exists publication_status text not null default 'draft'
    check (publication_status = 'draft'),
  add column if not exists is_verified boolean not null default false
    check (is_verified = false),
  add column if not exists official_verification_status text generated always as
    (coalesce(payload #>> '{quality,official}', 'unknown')) stored;

create table if not exists public.global_opportunity_ingest_batches (
  batch_id uuid primary key,
  checksum text not null,
  requested integer not null check (requested >= 0),
  mutated integer not null check (mutated between 0 and requested),
  recorded_at timestamptz not null default now()
);
alter table public.global_opportunity_ingest_batches enable row level security;
revoke all on public.global_opportunity_ingest_batches from public, anon, authenticated;
grant select, insert on public.global_opportunity_ingest_batches to service_role;

create or replace function public.stage_global_opportunity_batch(id uuid, batch jsonb)
returns table (requested integer, mutated integer, replayed boolean)
language plpgsql security invoker set search_path = pg_catalog, public
as $$
declare
  prior public.global_opportunity_ingest_batches;
  checksum text;
  batch_size integer;
  affected integer;
begin
  if id is null or batch is null or jsonb_typeof(batch) <> 'array' then
    raise exception 'A batch ID and a JSON array are required';
  end if;
  batch_size := jsonb_array_length(batch);
  if batch_size > 200 then
    raise exception 'Batch size exceeds 200';
  end if;
  checksum := encode(sha256(convert_to(batch::text, 'UTF8')), 'hex');
  perform pg_advisory_xact_lock(hashtextextended(id::text, 0));
  select * into prior from public.global_opportunity_ingest_batches where batch_id = id;
  if found then
    if prior.checksum <> checksum then
      raise exception 'Batch ID already used for different payload';
    end if;
    return query select prior.requested, prior.mutated, true;
    return;
  end if;
  select count(*)::integer into affected from public.upsert_global_opportunity_staging(batch);
  insert into public.global_opportunity_ingest_batches (batch_id, checksum, requested, mutated)
    values (id, checksum, batch_size, affected);
  return query select batch_size, affected, false;
end;
$$;
revoke all on function public.stage_global_opportunity_batch(uuid, jsonb) from public, anon, authenticated;
grant execute on function public.stage_global_opportunity_batch(uuid, jsonb) to service_role;
commit;
