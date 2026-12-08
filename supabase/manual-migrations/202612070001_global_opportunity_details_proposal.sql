-- Archived phase-one proposal. The staging migration supersedes direct legacy-table writes.
begin;

alter table public.opportunities
  add column if not exists global_details jsonb;

comment on column public.opportunities.global_details is
  'Versioned foreign opportunity details, qualification evidence, and application lifecycle.';

create unique index if not exists opportunities_global_ingestion_key
  on public.opportunities (source, external_id) where global_details is not null;

create index if not exists opportunities_global_status_priority
  on public.opportunities ((global_details ->> 'status'), (global_details ->> 'priority'))
  where global_details is not null;

create or replace view public.active_global_opportunities
with (security_invoker = true) as
select *
from public.opportunities
where publication_status = 'published'
  and review_status = 'approved'
  and is_verified is true
  and global_details -> 'duplicate_of' is null
  and global_details ->> 'status' in ('open', 'closing_soon', 'rolling')
  and (
    case
      when global_details #>> '{schedule,deadline_at}' is not null
        then (global_details #>> '{schedule,deadline_at}')::timestamptz > now()
      when global_details #>> '{schedule,deadline_date}' is not null
        then (global_details #>> '{schedule,deadline_date}')::date > (now() at time zone 'Pacific/Kiritimati')::date
      else global_details ->> 'status' = 'rolling'
    end
  );

commit;
