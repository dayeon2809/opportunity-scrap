begin;

create table if not exists public.global_opportunity_staging (
  source text not null,
  external_id text not null,
  official_key text not null unique check (official_key ~ '^[a-f0-9]{64}$'),
  validated_at timestamptz not null,
  payload jsonb not null check (
    jsonb_typeof(payload) = 'object'
    and (payload ->> 'source') is not distinct from source
    and (payload ->> 'external_id') is not distinct from external_id
    and (payload ->> 'official_key') is not distinct from official_key
  ),
  review_status text not null default 'needs_review'
    check (review_status in ('needs_review', 'approved', 'rejected')),
  created_at timestamptz not null default now(),
  primary key (source, external_id)
);

alter table public.global_opportunity_staging enable row level security;
revoke all on table public.global_opportunity_staging from public, anon, authenticated;
grant select, insert, update on table public.global_opportunity_staging to service_role;

create or replace function public.upsert_global_opportunity_staging(batch jsonb)
returns table (source text, external_id text)
language sql
security invoker
set search_path = pg_catalog, public
as $$
  insert into public.global_opportunity_staging as staged
    (source, external_id, official_key, validated_at, payload)
  select item.source, item.external_id, item.official_key, item.validated_at, item.payload
  from jsonb_to_recordset(batch) as item(
    source text, external_id text, official_key text, validated_at timestamptz, payload jsonb
  )
  on conflict on constraint global_opportunity_staging_pkey do update
    set official_key = excluded.official_key, validated_at = excluded.validated_at, payload = excluded.payload
    where staged.validated_at < excluded.validated_at
  returning staged.source, staged.external_id;
$$;

revoke all on function public.upsert_global_opportunity_staging(jsonb) from public, anon, authenticated;
grant execute on function public.upsert_global_opportunity_staging(jsonb) to service_role;

commit;
