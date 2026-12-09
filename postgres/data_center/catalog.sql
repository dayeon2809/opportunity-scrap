WITH audited AS (
  SELECT report_json->>'checked_at' AS checked_at, item
  FROM opportunity_api.latest_global_audit,
       LATERAL jsonb_array_elements(report_json->'records') item
  WHERE item#>>'{official,status}'='verified' AND starts_with(item#>>'{official,url}','https://')
), stage AS (
  SELECT DISTINCT ON (item#>>'{official,url}')
    'audit:' || md5(item#>>'{official,url}') AS id,coalesce(item->>'title_ko',item->>'title') AS title,
    item->>'summary_ko' AS summary,'international' AS scope,item->>'source' AS source,item->>'country' AS country,
    ARRAY(SELECT jsonb_array_elements_text(CASE WHEN jsonb_typeof(item->'genres')='array' THEN item->'genres' ELSE '[]'::jsonb END)) AS genres,
    ARRAY(SELECT jsonb_array_elements_text(CASE WHEN jsonb_typeof(item#>'{matching,application_units}')='array' THEN item#>'{matching,application_units}' ELSE '[]'::jsonb END)) AS application_units,
    item#>>'{matching,korea_eligibility}' AS korea_eligibility,
    CASE WHEN item#>>'{readiness,support,value}' IN ('true','false') THEN (item#>>'{readiness,support,value}')::boolean END AS economic_support,
    item->>'status' AS lifecycle,nullif(item#>>'{schedule,deadline_at}','')::timestamptz AS deadline_at,
    nullif(item#>>'{schedule,deadline_date}','')::date AS deadline_local_date,
    item#>>'{official,url}' AS official_url,'draft' AS publication_status,'needs_review' AS review_status,
    checked_at::timestamptz AS updated_at,item->>'type' AS opportunity_type,'official_audit' AS origin
  FROM audited
  WHERE %(environment)s='staging'
  ORDER BY item#>>'{official,url}',item->>'external_id'
), catalog AS MATERIALIZED (
  SELECT id::text AS id,title,summary,scope,source,country,genres,application_units,korea_eligibility,
         economic_support,lifecycle,deadline_at,deadline_local_date,official_url,
         publication_status,review_status,updated_at,NULL::text AS opportunity_type,'catalog' AS origin
  FROM opportunity_api.catalog
  UNION ALL
  SELECT * FROM stage WHERE NOT EXISTS (
    SELECT 1 FROM opportunity_api.catalog live WHERE live.official_url=stage.official_url
  )
)
