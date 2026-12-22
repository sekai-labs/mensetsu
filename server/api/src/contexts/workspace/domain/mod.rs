pub mod match_analysis;
pub mod repository;
pub use repository::*;

pub use match_analysis::*;

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::contexts::identity::domain::UserId;
use crate::shared::error::{AppError, Result};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
pub struct WorkspaceId(pub String);

impl Default for WorkspaceId {
    /// Generates a random UUID string to use as a workspace identifier.
    ///
    /// # Returns
    /// A new [`WorkspaceId`] wrapping a v4 UUID.
    fn default() -> Self {
        Self(Uuid::new_v4().to_string())
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum WorkspaceStatus {
    Pending,
    Processing,
    Ready,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum PipelinePhase {
    PreparingInput,
    AnalyzingResume,
    ReadingJobDescription,
    ResearchingCompany,
    ResearchingEngineeringEnvironment,
    ExtractingRoleRequirements,
    MappingResumeEvidence,
    ConstructingKnowledgeGraph,
    BuildingLearningPlan,
    GeneratingLessons,
    BuildingInterviewQuestionBook,
    FinalValidation,
    Ready,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum SeniorityLevel {
    Junior,
    Mid,
    Senior,
    Staff,
    Principal,
    Lead,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct Workspace {
    pub id: WorkspaceId,
    pub user_id: UserId,
    pub company_name: String,
    pub role_title: String,
    pub status: WorkspaceStatus,
    pub current_phase: PipelinePhase,
    pub progress_percent: u8,
    pub seniority: Option<SeniorityLevel>,
    pub target_date: Option<DateTime<Utc>>,
    pub prep_time_weeks: Option<u8>,
    pub user_prompt: Option<String>,
    pub current_objective: Option<String>,
    pub workflow_mode: String,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

impl Workspace {
    /// Constructs a new pending workspace, validating that enough information was supplied.
    ///
    /// Company and role are trimmed. Either may be blank only when a non-blank user
    /// prompt is present, in which case a placeholder value ("Target Company"/"Target
    /// Role") is stored. The initial status is `Pending`, progress is `0`, and the phase
    /// is `PreparingInput`. `workflow_mode` defaults to `hybrid` when a prompt exists
    /// and `static` otherwise.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the workspace.
    /// * `company_name` - Target company; may be blank if `user_prompt` is set.
    /// * `role_title` - Target role; may be blank if `user_prompt` is set.
    /// * `seniority` - Optional seniority level.
    /// * `target_date` - Optional target completion date (UTC).
    /// * `prep_time_weeks` - Optional preparation window in weeks.
    /// * `user_prompt` - Optional free-form goal used as the initial objective.
    /// * `workflow_mode` - Optional workflow mode override.
    ///
    /// # Returns
    /// A fully initialized, unsaved workspace.
    ///
    /// # Errors
    /// Returns `Validation` when both company and prompt are blank, or both role and
    /// prompt are blank.
    pub fn new(
        user_id: UserId,
        company_name: String,
        role_title: String,
        seniority: Option<SeniorityLevel>,
        target_date: Option<DateTime<Utc>>,
        prep_time_weeks: Option<u8>,
        user_prompt: Option<String>,
        workflow_mode: Option<String>,
    ) -> Result<Self> {
        let trimmed_company = company_name.trim();
        let trimmed_role = role_title.trim();

        if trimmed_company.is_empty() && user_prompt.as_deref().unwrap_or("").trim().is_empty() {
            return Err(AppError::Validation(
                "Either company name or prompt must be provided".into(),
            ));
        }
        if trimmed_role.is_empty() && user_prompt.as_deref().unwrap_or("").trim().is_empty() {
            return Err(AppError::Validation(
                "Either role title or prompt must be provided".into(),
            ));
        }

        let resolved_company = if trimmed_company.is_empty() {
            "Target Company".to_string()
        } else {
            trimmed_company.to_string()
        };

        let resolved_role = if trimmed_role.is_empty() {
            "Target Role".to_string()
        } else {
            trimmed_role.to_string()
        };

        let mode = workflow_mode.unwrap_or_else(|| {
            if user_prompt.is_some() {
                "hybrid".to_string()
            } else {
                "static".to_string()
            }
        });

        let now = Utc::now();
        Ok(Self {
            id: WorkspaceId::default(),
            user_id,
            company_name: resolved_company,
            role_title: resolved_role,
            status: WorkspaceStatus::Pending,
            current_phase: PipelinePhase::PreparingInput,
            progress_percent: 0,
            seniority,
            target_date,
            prep_time_weeks,
            user_prompt: user_prompt.clone(),
            current_objective: user_prompt,
            workflow_mode: mode,
            created_at: now,
            updated_at: now,
        })
    }

    /// Advances the pipeline phase, clamps progress to 100%, and refreshes the timestamp.
    ///
    /// Status is derived from the new phase: `Ready` and `Failed` set the matching
    /// terminal status, while any other phase marks the workspace `Processing`.
    ///
    /// # Arguments
    /// * `phase` - New pipeline phase.
    /// * `percent` - Reported completion percentage; values above 100 are clamped.
    ///
    /// # Returns
    /// Nothing; mutates the workspace in place.
    pub fn advance_progress(&mut self, phase: PipelinePhase, percent: u8) {
        self.current_phase = phase.clone();
        self.progress_percent = percent.min(100);
        self.updated_at = Utc::now();

        match phase {
            PipelinePhase::Ready => self.status = WorkspaceStatus::Ready,
            PipelinePhase::Failed => self.status = WorkspaceStatus::Failed,
            _ => self.status = WorkspaceStatus::Processing,
        }
    }
}
