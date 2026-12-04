use async_trait::async_trait;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};

use crate::contexts::identity::domain::UserId;
use crate::contexts::workspace::domain::{
    PipelinePhase, SeniorityLevel, Workspace, WorkspaceId, WorkspaceRepository, WorkspaceStatus,
};
use crate::contexts::workspace::infrastructure::db::Db;
use crate::shared::error::{AppError, Result};

#[derive(Debug, Serialize, Deserialize)]
struct WorkspaceDbRow {
    id: String,
    user_id: String,
    company_name: String,
    role_title: String,
    status: String,
    current_phase: String,
    progress_percent: u8,
    seniority: Option<String>,
    target_date: Option<String>,
    prep_time_weeks: Option<u8>,
    user_prompt: Option<String>,
    current_objective: Option<String>,
    workflow_mode: Option<String>,
    created_at: Option<String>,
    updated_at: Option<String>,
}

impl WorkspaceDbRow {
    /// Converts a database row into a domain workspace.
    ///
    /// Strips SurrealDB record prefixes/backticks from IDs, maps status/phase strings
    /// to enums (unknown values fall back to `Pending`/`PreparingInput`), parses
    /// RFC 3339 timestamps, defaults missing timestamps to now, and defaults a missing
    /// workflow mode to `hybrid`.
    ///
    /// # Returns
    /// The mapped workspace aggregate.
    fn into_domain(self) -> Workspace {
        let clean_id = self.id.replace("workspace:", "").replace('`', "");
        let clean_uid = self.user_id.replace("user:", "").replace('`', "");

        let status = match self.status.as_str() {
            "processing" => WorkspaceStatus::Processing,
            "ready" => WorkspaceStatus::Ready,
            "failed" => WorkspaceStatus::Failed,
            _ => WorkspaceStatus::Pending,
        };

        let current_phase = match self.current_phase.as_str() {
            "analyzing_resume" => PipelinePhase::AnalyzingResume,
            "reading_job_description" => PipelinePhase::ReadingJobDescription,
            "researching_company" => PipelinePhase::ResearchingCompany,
            "researching_engineering_environment" => {
                PipelinePhase::ResearchingEngineeringEnvironment
            }
            "extracting_role_requirements" => PipelinePhase::ExtractingRoleRequirements,
            "mapping_resume_evidence" => PipelinePhase::MappingResumeEvidence,
            "constructing_knowledge_graph" => PipelinePhase::ConstructingKnowledgeGraph,
            "building_learning_plan" => PipelinePhase::BuildingLearningPlan,
            "generating_lessons" => PipelinePhase::GeneratingLessons,
            "building_interview_question_book" => PipelinePhase::BuildingInterviewQuestionBook,
            "final_validation" => PipelinePhase::FinalValidation,
            "ready" => PipelinePhase::Ready,
            "failed" => PipelinePhase::Failed,
            _ => PipelinePhase::PreparingInput,
        };

        let seniority = self.seniority.and_then(|s| match s.as_str() {
            "junior" => Some(SeniorityLevel::Junior),
            "mid" => Some(SeniorityLevel::Mid),
            "senior" => Some(SeniorityLevel::Senior),
            "staff" => Some(SeniorityLevel::Staff),
            "principal" => Some(SeniorityLevel::Principal),
            "lead" => Some(SeniorityLevel::Lead),
            _ => None,
        });

        let target_date = self
            .target_date
            .and_then(|d| DateTime::parse_from_rfc3339(&d).ok())
            .map(|dt| dt.with_timezone(&Utc));

        let created_at = self
            .created_at
            .and_then(|d| DateTime::parse_from_rfc3339(&d).ok())
            .map(|dt| dt.with_timezone(&Utc))
            .unwrap_or_else(Utc::now);

        let updated_at = self
            .updated_at
            .and_then(|d| DateTime::parse_from_rfc3339(&d).ok())
            .map(|dt| dt.with_timezone(&Utc))
            .unwrap_or_else(Utc::now);

        Workspace {
            id: WorkspaceId(clean_id),
            user_id: UserId(clean_uid),
            company_name: self.company_name,
            role_title: self.role_title,
            status,
            current_phase,
            progress_percent: self.progress_percent,
            seniority,
            target_date,
            prep_time_weeks: self.prep_time_weeks,
            user_prompt: self.user_prompt,
            current_objective: self.current_objective,
            workflow_mode: self.workflow_mode.unwrap_or_else(|| "hybrid".to_string()),
            created_at,
            updated_at,
        }
    }
}

pub struct SurrealWorkspaceRepository {
    client: Db,
}

impl SurrealWorkspaceRepository {
    /// Wraps a database client for workspace persistence.
    ///
    /// # Arguments
    /// * `client` - SurrealDB client handle.
    ///
    /// # Returns
    /// A repository bound to that client.
    pub fn new(client: Db) -> Self {
        Self { client }
    }
}

#[async_trait]
impl WorkspaceRepository for SurrealWorkspaceRepository {
    /// Loads a workspace row by ID and maps it to the domain model.
    ///
    /// # Arguments
    /// * `id` - Workspace identifier; a `workspace:` prefix is tolerated.
    ///
    /// # Returns
    /// `Some(workspace)` when the record exists, otherwise `None`.
    ///
    /// # Errors
    /// Returns `Database` on query or deserialization failure.
    async fn find_by_id(&self, id: &WorkspaceId) -> Result<Option<Workspace>> {
        let clean_id = id.0.replace("workspace:", "").replace('`', "");
        let mut res = self
            .client
            .query("SELECT * FROM type::record('workspace', $id);")
            .bind(("id", clean_id.clone()))
            .await
            .map_err(|e| AppError::Database(e.to_string()))?;

        let item: Option<serde_json::Value> =
            res.take(0).map_err(|e| AppError::Database(e.to_string()))?;

        if let Some(val) = item {
            let row: WorkspaceDbRow = serde_json::from_value(val)
                .map_err(|e| AppError::Database(format!("Deserialization error: {e}")))?;
            Ok(Some(row.into_domain()))
        } else {
            Ok(None)
        }
    }

    /// Lists a user's workspaces with search/status filters and keyset pagination.
    ///
    /// The cursor is validated against the same owner and filters before any rows are
    /// returned. One extra row is fetched to compute `has_more`; the total count is
    /// computed in the same round trip.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are listed.
    /// * `cursor` - Last workspace ID from the previous page.
    /// * `cursor_timestamp` - Timestamp of that cursor row, required to resume ordering.
    /// * `limit` - Maximum page size.
    /// * `query` - Optional case-insensitive company/role substring filter.
    /// * `status` - Optional exact status filter; `None` means all statuses.
    ///
    /// # Returns
    /// The page of workspaces, the next cursor when more remain, and the total count
    /// of matching workspaces.
    ///
    /// # Errors
    /// Returns `Validation` for an invalid/stale cursor, and `Database` for query or
    /// deserialization failures.
    async fn find_by_user_id(
        &self,
        user_id: &UserId,
        cursor: Option<&str>,
        cursor_timestamp: Option<&str>,
        limit: usize,
        query: Option<&str>,
        status: Option<&str>,
    ) -> Result<(Vec<Workspace>, Option<String>, u64)> {
        let clean_uid = user_id.0.replace("user:", "").replace('`', "");
        let fetch_limit = limit.saturating_add(1) as i64;
        let mut res = self
            .client
            .query(
                "
                    LET $cur = IF !$cursor { NONE } ELSE {
                        (SELECT id, created_at FROM ONLY type::record('workspace', $cursor)
                         WHERE user_id = type::record('user', $user_id)
                           AND ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
                                OR string::lowercase(role_title) CONTAINS string::lowercase($q))
                           AND ($status_filter = '__all__' OR status = $status_filter))
                    };
                    RETURN !$cursor OR (
                        $cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp)
                    );
                    SELECT * FROM workspace
                    WHERE user_id = type::record('user', $user_id)
                      AND ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
                           OR string::lowercase(role_title) CONTAINS string::lowercase($q))
                      AND ($status_filter = '__all__' OR status = $status_filter)
                      AND ($cur = NONE OR created_at < $cur.created_at OR
                           (created_at = $cur.created_at AND id < $cur.id))
                    ORDER BY created_at DESC, id DESC
                    LIMIT $fetch_limit;
                    SELECT count() AS total_count FROM workspace
                    WHERE user_id = type::record('user', $user_id)
                      AND ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
                           OR string::lowercase(role_title) CONTAINS string::lowercase($q))
                      AND ($status_filter = '__all__' OR status = $status_filter)
                    GROUP ALL;
                ",
            )
            .bind(("user_id", clean_uid))
            .bind(("cursor", cursor.map(str::to_owned)))
            .bind(("cursor_timestamp", cursor_timestamp.map(str::to_owned)))
            .bind(("q", query.map(str::to_owned)))
            .bind(("status_filter", status.unwrap_or("__all__")))
            .bind(("fetch_limit", fetch_limit))
            .await
            .map_err(|e| AppError::Database(e.to_string()))?;

        let cursor_valid: Option<bool> = res
            .take(1)
            .map_err(|e| AppError::Database(format!("Failed to resolve workspace cursor: {e}")))?;
        if cursor_valid != Some(true) {
            return Err(AppError::Validation("Invalid cursor".into()));
        }
        let total_rows: Vec<serde_json::Value> =
            res.take(3).map_err(|e| AppError::Database(e.to_string()))?;
        let total_count = total_rows
            .first()
            .and_then(|row| row.get("total_count"))
            .and_then(serde_json::Value::as_u64)
            .ok_or_else(|| AppError::Database("Workspace count query returned no total".into()))?;
        let values: Vec<serde_json::Value> =
            res.take(2).map_err(|e| AppError::Database(e.to_string()))?;
        let has_more = values.len() > limit;
        let workspaces: Vec<Workspace> = values
            .into_iter()
            .take(limit)
            .map(|value| {
                let row: WorkspaceDbRow = serde_json::from_value(value)
                    .map_err(|e| AppError::Database(format!("Deserialization error: {e}")))?;
                Ok(row.into_domain())
            })
            .collect::<Result<_>>()?;
        let next_cursor = if has_more {
            workspaces.last().map(|workspace| workspace.id.0.clone())
        } else {
            None
        };
        Ok((workspaces, next_cursor, total_count))
    }
    /// Counts a user's workspaces grouped by stored status string.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are counted.
    ///
    /// # Returns
    /// `(status, count)` pairs from the grouped query.
    ///
    /// # Errors
    /// Returns `Database` when the query fails or a row lacks a status/count field.
    async fn count_by_user_id(&self, user_id: &UserId) -> Result<Vec<(String, u64)>> {
        let clean_uid = user_id.0.replace("user:", "").replace('`', "");
        let mut response = self
            .client
            .query(
                "SELECT status, count() AS count FROM workspace
                 WHERE user_id = type::record('user', $user_id)
                 GROUP BY status;",
            )
            .bind(("user_id", clean_uid))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
        let rows: Vec<serde_json::Value> = response
            .take(0)
            .map_err(|error| AppError::Database(error.to_string()))?;
        rows.into_iter()
            .map(|row| {
                let status = row
                    .get("status")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| {
                        AppError::Database("Workspace stats row has no status".into())
                    })?;
                let count = row
                    .get("count")
                    .and_then(serde_json::Value::as_u64)
                    .ok_or_else(|| AppError::Database("Workspace stats row has no count".into()))?;
                Ok((status.to_owned(), count))
            })
            .collect()
    }

    /// Upserts the full workspace record, mapping enums to their stored snake_case strings.
    ///
    /// # Arguments
    /// * `workspace` - Workspace state to write.
    ///
    /// # Returns
    /// `Ok(())` when the upsert succeeds.
    ///
    /// # Errors
    /// Returns `Database` when the upsert query fails.
    async fn save(&self, workspace: &Workspace) -> Result<()> {
        let query = "
            UPSERT type::record('workspace', $id) SET
                user_id = type::record('user', $user_id),
                company_name = $company_name,
                role_title = $role_title,
                status = $status,
                current_phase = $current_phase,
                progress_percent = $progress_percent,
                seniority = $seniority,
                target_date = $target_date,
                prep_time_weeks = $prep_time_weeks,
                user_prompt = $user_prompt,
                current_objective = $current_objective,
                workflow_mode = $workflow_mode,
                created_at = type::datetime($created_at),
                updated_at = type::datetime($updated_at);
        ";

        let status_str = match workspace.status {
            WorkspaceStatus::Processing => "processing",
            WorkspaceStatus::Ready => "ready",
            WorkspaceStatus::Failed => "failed",
            WorkspaceStatus::Pending => "pending",
        };

        let phase_str = match workspace.current_phase {
            PipelinePhase::AnalyzingResume => "analyzing_resume",
            PipelinePhase::ReadingJobDescription => "reading_job_description",
            PipelinePhase::ResearchingCompany => "researching_company",
            PipelinePhase::ResearchingEngineeringEnvironment => {
                "researching_engineering_environment"
            }
            PipelinePhase::ExtractingRoleRequirements => "extracting_role_requirements",
            PipelinePhase::MappingResumeEvidence => "mapping_resume_evidence",
            PipelinePhase::ConstructingKnowledgeGraph => "constructing_knowledge_graph",
            PipelinePhase::BuildingLearningPlan => "building_learning_plan",
            PipelinePhase::GeneratingLessons => "generating_lessons",
            PipelinePhase::BuildingInterviewQuestionBook => "building_interview_question_book",
            PipelinePhase::FinalValidation => "final_validation",
            PipelinePhase::Ready => "ready",
            PipelinePhase::Failed => "failed",
            PipelinePhase::PreparingInput => "preparing_input",
        };

        let seniority_str = workspace.seniority.as_ref().map(|s| {
            serde_json::to_value(s)
                .unwrap_or_default()
                .as_str()
                .unwrap_or("")
                .to_string()
        });

        self.client
            .query(query)
            .bind(("id", workspace.id.0.clone()))
            .bind(("user_id", workspace.user_id.0.clone()))
            .bind(("company_name", workspace.company_name.clone()))
            .bind(("role_title", workspace.role_title.clone()))
            .bind(("status", status_str))
            .bind(("current_phase", phase_str))
            .bind(("progress_percent", workspace.progress_percent as i64))
            .bind(("seniority", seniority_str))
            .bind(("target_date", workspace.target_date))
            .bind((
                "prep_time_weeks",
                workspace.prep_time_weeks.map(|w| w as i64),
            ))
            .bind(("user_prompt", workspace.user_prompt.clone()))
            .bind(("current_objective", workspace.current_objective.clone()))
            .bind(("workflow_mode", workspace.workflow_mode.clone()))
            .bind(("created_at", workspace.created_at.to_rfc3339()))
            .bind(("updated_at", workspace.updated_at.to_rfc3339()))
            .await
            .map_err(|e| AppError::Database(format!("Failed to save workspace: {e}")))?;
        Ok(())
    }

    /// Updates phase, derived status, progress, and timestamp for one workspace.
    ///
    /// Status is `ready`/`failed` for those terminal phases and `processing` otherwise.
    ///
    /// # Arguments
    /// * `id` - Workspace being updated.
    /// * `phase` - New pipeline phase.
    /// * `percent` - Completion percentage in `0..=100`.
    ///
    /// # Returns
    /// `Ok(())` when the update query succeeds.
    ///
    /// # Errors
    /// Returns `Database` when the update query fails.
    async fn update_progress(
        &self,
        id: &WorkspaceId,
        phase: PipelinePhase,
        percent: u8,
    ) -> Result<()> {
        let phase_str = match phase {
            PipelinePhase::AnalyzingResume => "analyzing_resume",
            PipelinePhase::ReadingJobDescription => "reading_job_description",
            PipelinePhase::ResearchingCompany => "researching_company",
            PipelinePhase::ResearchingEngineeringEnvironment => {
                "researching_engineering_environment"
            }
            PipelinePhase::ExtractingRoleRequirements => "extracting_role_requirements",
            PipelinePhase::MappingResumeEvidence => "mapping_resume_evidence",
            PipelinePhase::ConstructingKnowledgeGraph => "constructing_knowledge_graph",
            PipelinePhase::BuildingLearningPlan => "building_learning_plan",
            PipelinePhase::GeneratingLessons => "generating_lessons",
            PipelinePhase::BuildingInterviewQuestionBook => "building_interview_question_book",
            PipelinePhase::FinalValidation => "final_validation",
            PipelinePhase::Ready => "ready",
            PipelinePhase::Failed => "failed",
            PipelinePhase::PreparingInput => "preparing_input",
        };

        let status_str = match phase {
            PipelinePhase::Ready => "ready",
            PipelinePhase::Failed => "failed",
            _ => "processing",
        };

        self.client
            .query("UPDATE type::record('workspace', $id) SET current_phase = $phase, status = $status, progress_percent = $percent, updated_at = time::now();")
            .bind(("id", id.0.clone()))
            .bind(("phase", phase_str))
            .bind(("status", status_str))
            .bind(("percent", percent as i64))
            .await
            .map_err(|e| AppError::Database(e.to_string()))?;

        Ok(())
    }
}
