WITH sources AS (
  SELECT r.source,coalesce(s.configuration->>'official_url',s.configuration->>'url') AS official_url,
    r.last_run_at,r.last_success_at,r.recent_count,r.outcome,
    CASE
      WHEN r.last_error IS NULL THEN NULL
      WHEN r.last_error ~* 'timeout|timed out' THEN '응답 시간 초과'
      WHEN r.last_error ~* '403|forbidden|captcha' THEN '접근 제한'
      WHEN r.last_error ~* '404|not found' THEN '원문 경로 없음'
      WHEN r.last_error ~* '429|rate.limit' THEN '호출 한도'
      WHEN r.last_error ~* 'parse|selector' THEN '형식 또는 파서 오류'
      ELSE '수집 오류 · 상세는 수집 원장 확인'
    END AS error
  FROM opportunity_inventory.global_source_runs r LEFT JOIN opportunity_inventory.source_registry s USING(source)
  ORDER BY r.last_run_at DESC,r.source LIMIT 200
)
SELECT json_build_object('sources',coalesce((SELECT json_agg(sources ORDER BY sources.last_run_at DESC,sources.source) FROM sources),'[]')) AS data
