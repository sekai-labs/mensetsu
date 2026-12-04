use std::sync::Arc;

use crate::contexts::identity::domain::UserId;
use crate::contexts::workflow::domain::{RunOwnership, WorkflowRunId, WorkflowRunRepository};
use crate::contexts::workspace::domain::{WorkspaceId, WorkspaceRepository};
use crate::shared::error::{AppError, Result};

pub struct WorkflowService {
    workflow_repo: Arc<dyn WorkflowRunRepository>,
    workspace_repo: Arc<dyn WorkspaceRepository>,
}

impl WorkflowService {
    /// Creates a workflow service backed by the given run and workspace repositories.
    ///
    /// # Arguments
    /// * `workflow_repo` - Repository used to look up workflow runs and their workspace.
    /// * `workspace_repo` - Repository used to verify workspace ownership.
    ///
    /// # Returns
    /// A service holding both repositories for authorization and listing operations.
    pub fn new(
        workflow_repo: Arc<dyn WorkflowRunRepository>,
        workspace_repo: Arc<dyn WorkspaceRepository>,
    ) -> Self {
        Self {
            workflow_repo,
            workspace_repo,
        }
    }

    /// Verifies that a workflow run exists and belongs to a workspace owned by the user.
    ///
    /// Resolution goes run → workspace → owner. A missing run, missing workspace, or
    /// non-owning user all surface as `NotFound` so callers cannot probe run IDs.
    ///
    /// # Arguments
    /// * `run_id` - Workflow run being authorized.
    /// * `user_id` - User requesting access; must equal the workspace owner.
    ///
    /// # Returns
    /// The resolved [`RunOwnership`] linking run, workspace, and user.
    ///
    /// # Errors
    /// Returns `NotFound` when the run or its workspace does not exist, or when the
    /// workspace is owned by a different user. Propagates repository errors.
    pub async fn authorize_run(
        &self,
        run_id: &WorkflowRunId,
        user_id: &UserId,
    ) -> Result<RunOwnership> {
        let not_found_err = AppError::NotFound(format!("Workflow run {} not found", run_id.0));

        let ws_id = self
            .workflow_repo
            .find_workspace_id(run_id)
            .await?
            .ok_or_else(|| not_found_err.clone())?;

        let workspace = self
            .workspace_repo
            .find_by_id(&ws_id)
            .await?
            .ok_or_else(|| not_found_err.clone())?;

        if workspace.user_id != *user_id {
            return Err(not_found_err);
        }

        Ok(RunOwnership::new(run_id.clone(), ws_id, user_id.clone()))
    }

    /// Lists workflow run IDs owned by a user, optionally filtered by workspace, status, or type.
    ///
    /// When a workspace filter is supplied, ownership of that workspace is checked first
    /// so an unauthorized caller cannot enumerate runs by guessing workspace IDs.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose runs are listed.
    /// * `workspace_id` - Optional workspace filter; must be owned by `user_id`.
    /// * `status` - Optional run status filter.
    /// * `run_type` - Optional run type filter.
    /// * `limit` - Maximum number of run IDs to return (page size).
    /// * `cursor` - Opaque pagination cursor from a previous call.
    ///
    /// # Returns
    /// A page of run IDs plus the cursor for the next page, or `None` when exhausted.
    ///
    /// # Errors
    /// Returns `Forbidden` when the workspace is not owned by the user, `NotFound`
    /// when it does not exist, and propagates repository/cursor errors.
    pub async fn list_user_run_ids(
        &self,
        user_id: &UserId,
        workspace_id: Option<&WorkspaceId>,
        status: Option<&str>,
        run_type: Option<&str>,
        limit: usize,
        cursor: Option<&str>,
    ) -> Result<(Vec<WorkflowRunId>, Option<String>)> {
        if let Some(ws_id) = workspace_id {
            let ws = self
                .workspace_repo
                .find_by_id(ws_id)
                .await?
                .ok_or_else(|| AppError::NotFound(format!("Workspace {} not found", ws_id.0)))?;

            if ws.user_id != *user_id {
                return Err(AppError::Forbidden(
                    "Access denied: You do not own this workspace".into(),
                ));
            }
        }

        self.workflow_repo
            .list_user_run_ids(user_id, workspace_id, status, run_type, limit, cursor)
            .await
    }
}
