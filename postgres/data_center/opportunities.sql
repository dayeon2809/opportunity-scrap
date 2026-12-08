, filtered AS (
  SELECT * FROM catalog
  WHERE (%(q)s = '' OR strpos(lower(concat_ws(' ',title,summary,source)),lower(%(q)s)) > 0)
    AND (%(scope)s = '' OR scope = %(scope)s) AND (%(country)s = '' OR country = %(country)s)
    AND (%(genre)s = '' OR %(genre)s = ANY(genres)) AND (%(unit)s = '' OR %(unit)s = ANY(application_units))
    AND (%(type)s = '' OR opportunity_type = %(type)s)
    AND (%(eligible)s = '' OR korea_eligibility = %(eligible)s)
    AND (%(funded)s = '' OR economic_support::text = %(funded)s)
    AND (%(detail)s = '' OR id::text = %(detail)s)
), page AS (
  SELECT * FROM filtered ORDER BY updated_at DESC,id LIMIT %(limit)s::integer OFFSET %(offset)s::integer
)
SELECT json_build_object('totalFiltered',(SELECT count(*) FROM filtered),'opportunities',coalesce((SELECT json_agg(page ORDER BY page.updated_at DESC,page.id) FROM page),'[]')) AS data
