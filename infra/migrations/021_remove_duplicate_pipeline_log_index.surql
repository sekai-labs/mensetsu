-- Forward-only cleanup for migration 020, which defined
-- idx_pipeline_log_workspace_timestamp on the same columns as the canonical
-- idx_pipeline_log_ws from migration 005 and schema.surql. Databases that
-- already recorded 020 receive this removal; fresh replays apply 020 then 021.
REMOVE INDEX IF EXISTS idx_pipeline_log_workspace_timestamp ON TABLE pipeline_log;
