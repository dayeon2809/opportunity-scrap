do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'opportunity_api_reader') then
        create role opportunity_api_reader nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'opportunity_api_reviewer') then
        create role opportunity_api_reviewer nologin;
    end if;
end $$;

grant usage on schema opportunity_api to opportunity_api_reader, opportunity_api_reviewer;
grant usage on schema opportunity_inventory to opportunity_api_reviewer;
grant select on opportunity_api.public_active to opportunity_api_reader;
grant select (id, title, updated_at, publication_status, review_status),
    update (review_status, updated_at) on opportunity_api.catalog to opportunity_api_reviewer;
grant select (source, last_run_at, outcome) on opportunity_inventory.global_source_runs to opportunity_api_reviewer;
