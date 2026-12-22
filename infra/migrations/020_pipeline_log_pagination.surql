DEFINE INDEX IF NOT EXISTS idx_pipeline_log_workspace_timestamp ON TABLE pipeline_log COLUMNS workspace_id, timestamp;
