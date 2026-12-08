WITH crawl AS (
  SELECT id,started_at,finished_at,
    report->'new' AS new, report->'changed' AS changed, report->'duplicates' AS duplicates,
    report->'closed' AS closed_count, report->'failed' AS failed
  FROM opportunity_inventory.daily_run_reports ORDER BY finished_at DESC LIMIT 30
)
SELECT json_build_object('crawl',coalesce((SELECT json_agg(crawl ORDER BY crawl.finished_at DESC,crawl.id) FROM crawl),'[]')) AS data
