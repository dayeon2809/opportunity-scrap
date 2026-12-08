create schema if not exists opportunity_api;
revoke all on schema opportunity_api from public;

create table if not exists opportunity_api.catalog (
    id uuid primary key default gen_random_uuid(),
    source text not null,
    external_id text not null,
    official_key text unique,
    scope text not null check (scope in ('domestic','international')),
    country text,
    genres text[] not null default '{}',
    application_units text[] not null default '{}',
    korea_eligibility text not null default 'unknown'
        check (korea_eligibility in ('eligible','conditional','ineligible','unknown')),
    economic_support boolean,
    lifecycle text not null check (lifecycle in ('open','closing_soon','rolling','upcoming','closed','cancelled','unknown')),
    official_verified boolean not null default false,
    deadline_at timestamptz,
    deadline_local_date date,
    title text not null,
    summary text,
    official_url text not null check (official_url like 'https://%'),
    publication_status text not null default 'draft' check (publication_status in ('draft','published','archived')),
    review_status text not null default 'needs_review' check (review_status in ('needs_review','approved','rejected')),
    is_verified boolean not null default false,
    updated_at timestamptz not null default now(),
    search tsvector generated always as (
        to_tsvector('simple'::regconfig, title || ' ' || coalesce(summary,''))
    ) stored,
    unique (source, external_id),
    check (publication_status <> 'published' or (review_status = 'approved' and is_verified and official_verified))
);

create index if not exists catalog_public_latest
    on opportunity_api.catalog (updated_at desc, id desc)
    where publication_status = 'published' and review_status = 'approved' and is_verified and official_verified;
create index if not exists catalog_public_deadline
    on opportunity_api.catalog (deadline_at, id)
    where publication_status = 'published' and review_status = 'approved' and is_verified and official_verified;
create index if not exists catalog_facets on opportunity_api.catalog (scope, country, korea_eligibility, economic_support);
create index if not exists catalog_genres on opportunity_api.catalog using gin (genres);
create index if not exists catalog_units on opportunity_api.catalog using gin (application_units);
create index if not exists catalog_keywords on opportunity_api.catalog using gin (search);
create index if not exists catalog_pending on opportunity_api.catalog (updated_at desc, id desc)
    where review_status = 'needs_review';

create or replace view opportunity_api.public_active as
select id, scope, country, genres, application_units, korea_eligibility,
       economic_support, lifecycle, deadline_at, deadline_local_date, title, summary, official_url, updated_at, search
from opportunity_api.catalog
where publication_status = 'published' and review_status = 'approved' and is_verified and official_verified
  and lifecycle in ('open','closing_soon','rolling')
  and korea_eligibility <> 'ineligible'
  and coalesce(deadline_at > now(),
               deadline_local_date > (now() at time zone 'Pacific/Kiritimati')::date,
               lifecycle = 'rolling');
revoke all on opportunity_api.catalog, opportunity_api.public_active from public;
