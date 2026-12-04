-- Workflow revision accounting and bounded collection query indexes.
DEFINE FIELD IF NOT EXISTS final_revisions_used ON TABLE workflow_run TYPE int DEFAULT 0;
DEFINE FIELD IF NOT EXISTS final_revision_target ON TABLE workflow_run TYPE option<string>;
UPDATE workflow_run SET final_revisions_used = 0 WHERE final_revisions_used = NONE;

DEFINE FIELD IF NOT EXISTS superseded_in_revision ON TABLE workflow_task TYPE option<int>;
DEFINE INDEX IF NOT EXISTS idx_execution_event_event_id ON TABLE execution_event COLUMNS event_id UNIQUE;

DEFINE INDEX IF NOT EXISTS idx_resume_upload_user_status_created ON TABLE resume_upload COLUMNS user_id, status, created_at;
DEFINE INDEX IF NOT EXISTS idx_workspace_user_status_created ON TABLE workspace COLUMNS user_id, status, created_at;
DEFINE INDEX IF NOT EXISTS idx_job_application_user_status_created ON TABLE job_application COLUMNS user_id, status, created_at;
DEFINE INDEX IF NOT EXISTS idx_job_application_user_created ON TABLE job_application COLUMNS user_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_source_workspace_retrieved ON TABLE source COLUMNS workspace_id, retrieved_at;
DEFINE INDEX IF NOT EXISTS idx_source_workspace_type_retrieved ON TABLE source COLUMNS workspace_id, source_type, retrieved_at;
DEFINE INDEX IF NOT EXISTS idx_claim_workspace_created ON TABLE claim COLUMNS workspace_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_claim_workspace_type_created ON TABLE claim COLUMNS workspace_id, claim_type, created_at;
DEFINE INDEX IF NOT EXISTS idx_learning_workspace_created ON TABLE learning_unit COLUMNS workspace_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_learning_workspace_completed_created ON TABLE learning_unit COLUMNS workspace_id, completed, created_at;
DEFINE INDEX IF NOT EXISTS idx_question_workspace_created ON TABLE interview_question COLUMNS workspace_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_question_workspace_category_created ON TABLE interview_question COLUMNS workspace_id, category, created_at;
DEFINE INDEX IF NOT EXISTS idx_question_workspace_difficulty_created ON TABLE interview_question COLUMNS workspace_id, difficulty, created_at;
DEFINE INDEX IF NOT EXISTS idx_pipeline_execution_workspace_status ON TABLE pipeline_execution COLUMNS workspace_id, status;
DEFINE INDEX IF NOT EXISTS idx_workflow_run_user_created ON TABLE workflow_run COLUMNS user_id, created_at;
DEFINE INDEX IF NOT EXISTS idx_workflow_run_user_status_created ON TABLE workflow_run COLUMNS user_id, status, created_at;
