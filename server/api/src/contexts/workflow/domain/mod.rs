pub mod repository;
pub use repository::*;

use serde::{Deserialize, Serialize};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::contexts::identity::domain::UserId;
use crate::contexts::workspace::domain::WorkspaceId;
use crate::shared::error::{AppError, Result};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash, ToSchema)]
pub struct WorkflowRunId(pub String);

impl Default for WorkflowRunId {
    /// Generates a fresh random run identifier of the form `run_<uuid>`.
    ///
    /// # Returns
    /// A unique [`WorkflowRunId`] suitable for a new workflow run.
    fn default() -> Self {
        Self(format!("run_{}", Uuid::new_v4()))
    }
}

impl std::fmt::Display for WorkflowRunId {
    /// Formats the run ID as its raw inner string.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// `Ok(())` when the inner identifier was written, or a formatting error.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.0)
    }
}

impl WorkflowRunId {
    /// Normalizes a raw identifier into a workflow run ID.
    ///
    /// Trims surrounding whitespace, strips a `workflow_run:` record prefix, and
    /// removes backticks so callers can accept both plain and SurrealDB-style IDs.
    ///
    /// # Arguments
    /// * `id` - Raw identifier from a request, record, or URL.
    ///
    /// # Returns
    /// The normalized run ID.
    ///
    /// # Errors
    /// Returns `Validation` when the identifier is empty after trimming.
    pub fn new(id: impl Into<String>) -> Result<Self> {
        let clean = id.into().trim().to_string();
        if clean.is_empty() {
            return Err(AppError::Validation(
                "Workflow run ID cannot be empty".into(),
            ));
        }
        let clean = clean.replace("workflow_run:", "").replace('`', "");
        Ok(Self(clean))
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
pub struct RunOwnership {
    pub run_id: WorkflowRunId,
    pub workspace_id: WorkspaceId,
    pub user_id: UserId,
}

impl RunOwnership {
    /// Bundles the run, its workspace, and the owning user into one authorization result.
    ///
    /// # Arguments
    /// * `run_id` - Authorized workflow run.
    /// * `workspace_id` - Workspace that owns the run.
    /// * `user_id` - User who owns the workspace.
    ///
    /// # Returns
    /// A [`RunOwnership`] carrying the verified relationship.
    pub fn new(run_id: WorkflowRunId, workspace_id: WorkspaceId, user_id: UserId) -> Self {
        Self {
            run_id,
            workspace_id,
            user_id,
        }
    }
}
