-- Run after inventory.sql, api_preview.sql and api_roles.sql.
-- Optional details preserve existing downstream and domestic callers.
begin;
alter table opportunity_api.catalog
  add column if not exists global_details jsonb not null default '{}'
    check (jsonb_typeof(global_details) = 'object');

create or replace view opportunity_api.public_global_active as
select a.id, a.scope, a.country, a.genres, a.application_units, a.korea_eligibility,
       a.economic_support, a.lifecycle, a.deadline_at, a.deadline_local_date, a.title, a.summary, a.official_url,
       a.updated_at, a.search,
       jsonb_strip_nulls(jsonb_build_object(
         'organizer', c.global_details->'organizer', 'city', c.global_details->'city',
         'region', c.global_details->'region', 'type', c.global_details->'type',
         'application_url', c.global_details->'application_url',
         'verified_at', c.global_details->'verified_at',
         'deadline_local_time', c.global_details->'deadline_local_time',
         'deadline_boundary', c.global_details->'deadline_boundary',
         'deadline_timezone', c.global_details->'deadline_timezone',
         'official_image_url', c.global_details->'official_image_url',
         'target', c.global_details->'target', 'own_costs', c.global_details->'own_costs',
         'benefits', c.global_details->'benefits'
       )) as details
from opportunity_api.public_active a
join opportunity_api.catalog c using (id)
where a.scope = 'international';

-- Only the authenticated review endpoint may read the latest internal verification result.
create or replace view opportunity_api.latest_global_audit as
select id, checked_at, report_json
from opportunity_inventory.global_validation_runs
order by checked_at desc, audit_order desc limit 1;
revoke all on opportunity_api.public_global_active, opportunity_api.latest_global_audit from public;
grant select on opportunity_api.public_global_active to opportunity_api_reader;
grant select on opportunity_api.latest_global_audit to opportunity_api_reviewer;
grant select (official_key, is_verified) on opportunity_api.catalog to opportunity_api_reviewer;
commit;
