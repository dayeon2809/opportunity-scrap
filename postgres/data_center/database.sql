SELECT json_build_object('database',json_build_object(
    'version',current_setting('server_version'),'transaction_read_only',current_setting('transaction_read_only'),
    'tables',json_build_array(
      json_build_object('schema','opportunity_api','table','catalog','rows',(SELECT count(*) FROM opportunity_api.catalog)),
      json_build_object('schema','opportunity_inventory','table','opportunities','rows',(SELECT count(*) FROM opportunity_inventory.opportunities)),
      json_build_object('schema','opportunity_inventory','table','source_registry','rows',(SELECT count(*) FROM opportunity_inventory.source_registry)),
      json_build_object('schema','opportunity_inventory','table','global_source_runs','rows',(SELECT count(*) FROM opportunity_inventory.global_source_runs)),
      json_build_object('schema','opportunity_inventory','table','daily_run_reports','rows',(SELECT count(*) FROM opportunity_inventory.daily_run_reports)),
      json_build_object('schema','opportunity_inventory','table','migration_batches','rows',(SELECT count(*) FROM opportunity_inventory.migration_batches))
    ),
    'migration', (SELECT json_build_object('batches',count(*),'inserted',coalesce(sum(inserted) FILTER (WHERE entity='opportunities'),0),'last_at',max(recorded_at))
                  FROM opportunity_inventory.migration_batches),
    'integrity', (SELECT count(*) FROM catalog WHERE publication_status='published' AND review_status<>'approved')
  )) AS data
