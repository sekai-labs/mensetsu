DEFINE FIELD IF NOT EXISTS review_status ON TABLE artifact TYPE string ASSERT $value IN ['pending', 'approved', 'rejected', 'superseded'] DEFAULT 'approved';
UPDATE artifact SET review_status = 'approved' WHERE review_status IS NONE;
DEFINE INDEX IF NOT EXISTS idx_artifact_run_created ON TABLE artifact COLUMNS run_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_artifact_run_review_created ON TABLE artifact COLUMNS run_id, review_status, created_at;
DEFINE INDEX IF NOT EXISTS idx_workspace_user_created ON TABLE workspace COLUMNS user_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_agent_execution_run_started ON TABLE agent_execution COLUMNS run_id, started_at;
DEFINE INDEX IF NOT EXISTS idx_delegated_to_run_created ON TABLE delegated_to COLUMNS run_id, created_at, delegation_id;
DEFINE INDEX IF NOT EXISTS idx_tool_invocation_execution_started ON TABLE tool_invocation COLUMNS execution_id, started_at;
