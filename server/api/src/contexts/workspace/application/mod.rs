pub mod dtos;
pub use dtos::*;

use crate::contexts::identity::domain::UserId;
use crate::contexts::workspace::domain::{Workspace, WorkspaceId, WorkspaceRepository};
use crate::shared::error::{AppError, Result};
use std::sync::Arc;

pub struct WorkspaceService {
    repository: Arc<dyn WorkspaceRepository>,
}

impl WorkspaceService {
    /// Creates a workspace service over the given repository.
    ///
    /// # Arguments
    /// * `repository` - Persistence port for workspaces.
    ///
    /// # Returns
    /// A service that delegates all workspace operations to `repository`.
    pub fn new(repository: Arc<dyn WorkspaceRepository>) -> Self {
        Self { repository }
    }

    /// Builds a validated workspace aggregate from a create request without persisting it.
    ///
    /// Missing optional company and role fields default to empty strings; all other
    /// fields are forwarded to [`Workspace::new`], which enforces domain invariants.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the new workspace.
    /// * `dto` - Validated create request payload.
    ///
    /// # Returns
    /// The constructed, not-yet-saved workspace.
    ///
    /// # Errors
    /// Propagates validation errors from [`Workspace::new`].
    pub fn build_workspace(
        &self,
        user_id: UserId,
        dto: &CreateWorkspaceRequestDto,
    ) -> Result<Workspace> {
        Workspace::new(
            user_id,
            dto.company_name.clone().unwrap_or_default(),
            dto.role_title.clone().unwrap_or_default(),
            dto.seniority.clone(),
            dto.target_date,
            dto.prep_time_weeks,
            dto.prompt.clone(),
            dto.workflow_mode.clone(),
        )
    }

    /// Builds and persists a new workspace for the given user.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the new workspace.
    /// * `dto` - Create request payload.
    ///
    /// # Returns
    /// The persisted workspace.
    ///
    /// # Errors
    /// Propagates validation failures from construction and storage errors on save.
    pub async fn create_workspace(
        &self,
        user_id: UserId,
        dto: CreateWorkspaceRequestDto,
    ) -> Result<Workspace> {
        let workspace = self.build_workspace(user_id, &dto)?;
        self.repository.save(&workspace).await?;
        Ok(workspace)
    }

    /// Loads a workspace and asserts that it belongs to the requesting user.
    ///
    /// # Arguments
    /// * `id` - Workspace identifier.
    /// * `user_id` - Caller whose ownership is checked.
    ///
    /// # Returns
    /// The owned workspace.
    ///
    /// # Errors
    /// Returns `NotFound` when the workspace does not exist and `Forbidden` when it
    /// belongs to another user.
    pub async fn get_workspace(&self, id: &WorkspaceId, user_id: &UserId) -> Result<Workspace> {
        let workspace = self
            .repository
            .find_by_id(id)
            .await?
            .ok_or_else(|| AppError::NotFound(format!("Workspace {} not found", id.0)))?;

        if workspace.user_id != *user_id {
            return Err(AppError::Forbidden(
                "Access denied: You do not own this workspace".into(),
            ));
        }

        Ok(workspace)
    }

    /// Lists a user's workspaces with optional search/status filters and cursor pagination.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are listed.
    /// * `cursor` - Opaque pagination cursor from the previous page.
    /// * `cursor_timestamp` - Sort-key timestamp paired with `cursor`.
    /// * `limit` - Maximum page size.
    /// * `query` - Optional free-text search filter.
    /// * `status` - Optional workspace status filter.
    ///
    /// # Returns
    /// The workspace page, the next-page cursor (or `None`), and the total matching count.
    ///
    /// # Errors
    /// Propagates repository/query failures.
    pub async fn list_workspaces(
        &self,
        user_id: &UserId,
        cursor: Option<&str>,
        cursor_timestamp: Option<&str>,
        limit: usize,
        query: Option<&str>,
        status: Option<&str>,
    ) -> Result<(Vec<Workspace>, Option<String>, u64)> {
        self.repository
            .find_by_user_id(user_id, cursor, cursor_timestamp, limit, query, status)
            .await
    }

    /// Aggregates a user's workspace counts by status into a stats DTO.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are counted.
    ///
    /// # Returns
    /// Total workspace count and a status → count breakdown.
    ///
    /// # Errors
    /// Propagates repository count failures.
    pub async fn workspace_stats(&self, user_id: &UserId) -> Result<WorkspaceStatsDto> {
        let counts = self.repository.count_by_user_id(user_id).await?;
        let total = counts.iter().map(|(_, count)| count).sum();
        Ok(WorkspaceStatsDto {
            total,
            by_status: counts.into_iter().collect(),
        })
    }

    /// Records pipeline progress (phase and percentage) for a workspace.
    ///
    /// # Arguments
    /// * `id` - Workspace being updated.
    /// * `phase` - Current pipeline phase.
    /// * `percent` - Completion percentage, expected in `0..=100`.
    ///
    /// # Returns
    /// `Ok(())` once the update is persisted.
    ///
    /// # Errors
    /// Propagates repository/update failures.
    pub async fn update_progress(
        &self,
        id: &WorkspaceId,
        phase: crate::contexts::workspace::domain::PipelinePhase,
        percent: u8,
    ) -> Result<()> {
        self.repository.update_progress(id, phase, percent).await
    }
}
