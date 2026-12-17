-- 통합 콘텐츠 조회 스키마. 기존 public 테이블은 읽기만 하고(뷰), 데이터를 복사·변경하지 않는다.
-- 공연(public.performances) · 국내 기회(public.opportunities) · 해외 기회(opportunity_inventory)를 한 곳에서 조회한다.
create schema if not exists content;

create or replace view content.performances as
select p.id, p.title, p.venue, p.start_date, p.end_date, p.genre, p.category, p.organizer, p.poster_url, p.source_url, p.ticket_url,
       p.external_id, p.status, (p.status = 'published') as is_public,
       (p.status = 'published' and p.end_date >= (now() at time zone 'Asia/Seoul')::date) as is_current,
       p.updated_at
from public.performances p;

-- 국내 기회: 서울 우선 정렬. 기관 소재지는 수집하지 않으므로 비워 둔다(임의 추정 금지).
create or replace view content.opportunities_domestic as
select o.id, o.source, o.external_id, o.title, o.organization, o.opportunity_type, o.source_url, o.application_url,
       o.region as program_region,
       null::text as institution_location,
       o.target_audience as eligibility, o.art_genres, o.application_start_at, o.deadline,
       o.lifecycle_status, o.review_status, o.publication_status,
       (o.publication_status = 'published') as is_public,
       (o.lifecycle_status in ('open','upcoming') and coalesce(o.raw_data->>'application_status', 'open') in ('open','rolling')
        and (o.application_start_at is null or o.application_start_at <= now())
        and (o.deadline > now() or (o.deadline is null and o.raw_data->>'application_status' = 'rolling'))) is true as is_open,
       case
         when o.region is null then 5
         when o.region ~ '^서울(,|$)' then 1
         when o.region like '%전국%' or length(o.region) - length(replace(o.region, ',', '')) >= 7 then 2
         when o.region ~ '(경기|인천)' then 3
         when o.region ~ '해외' then 6
         else 4
       end as seoul_rank,
       case
         when o.region is null then '미확인'
         when o.region ~ '^서울(,|$)' then '서울'
         when o.region like '%전국%' or length(o.region) - length(replace(o.region, ',', '')) >= 7 then '전국 대상'
         when o.region ~ '(경기|인천)' then '경기·인천'
         when o.region ~ '해외' then '해외'
         else '기타 지역'
       end as region_group,
       o.updated_at
from public.opportunities o;

do $$
begin
  if to_regclass('opportunity_inventory.opportunities') is not null then
    execute $v$
      create or replace view content.opportunities_global as
      select i.source, i.external_id, i.title, i.organization, i.source_url,
             i.normalized_json as normalized, (jsonb_array_length(i.validation_errors) = 0
              and i.normalized_json #>> '{global_details,status}' in ('open','closing_soon','rolling')
              -- Feed refresh can lag a deadline. Date-only calls stay open through the last possible local day.
              and case
                when d.deadline_at ~ '(Z|[+-][0-9]{2}:[0-9]{2})$'
                  and pg_input_is_valid(d.deadline_at, 'timestamp with time zone')
                then d.deadline_at::timestamptz > now()
                else true
              end
              and case
                when d.deadline_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
                  and pg_input_is_valid(d.deadline_date, 'date')
                then d.deadline_date::date >= (now() at time zone 'Etc/GMT+12')::date
                else true
              end) is true as valid,
             i.first_seen_at, i.last_seen_at
      from opportunity_inventory.opportunities i
      cross join lateral (
        select i.normalized_json #>> '{global_details,schedule,deadline_at}' as deadline_at,
               i.normalized_json #>> '{global_details,schedule,deadline_date}' as deadline_date
      ) d
      where i.source in (select source from opportunity_inventory.source_registry)
    $v$;
  end if;
end $$;

-- 수집·DB 적용·공개·CMS 노출 건수 대조(누락 점검용)
create or replace view content.count_check as
select 'performances' as kind, count(*) as db_applied, count(*) filter (where is_public) as public_count,
       count(*) filter (where is_current) as cms_visible from content.performances
union all
select 'opportunities_domestic', count(*), count(*) filter (where is_public),
       count(*) filter (where is_public and is_open) from content.opportunities_domestic;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'content_reader') then create role content_reader nologin; end if;
end $$;
grant usage on schema content to content_reader;
grant select on content.performances, content.opportunities_domestic, content.count_check to content_reader;
do $$
begin
  if to_regclass('content.opportunities_global') is not null then
    grant select on content.opportunities_global to content_reader;
  end if;
end $$;
