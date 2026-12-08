, counts AS (
  SELECT count(*) AS total, count(*) FILTER (WHERE scope='domestic') AS domestic,
    count(*) FILTER (WHERE scope='international') AS international,
    count(*) FILTER (WHERE lifecycle IN ('open','closing_soon','rolling') AND
      coalesce(deadline_at > now(),deadline_local_date >= (now() AT TIME ZONE 'Asia/Seoul')::date,true)) AS active,
    count(*) FILTER (WHERE lifecycle IN ('closed','cancelled') OR deadline_at <= now()
      OR deadline_local_date < (now() AT TIME ZONE 'Asia/Seoul')::date) AS closed,
    count(*) FILTER (WHERE review_status='needs_review') AS pending,
    count(*) FILTER (WHERE publication_status='published' AND review_status='approved') AS published,
    max(updated_at) AS last_updated FROM catalog
)
SELECT json_build_object('overview',(SELECT row_to_json(counts) FROM counts)) AS data
