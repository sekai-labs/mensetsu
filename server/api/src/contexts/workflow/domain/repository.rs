use async_trait::async_trait;

use crate::contexts::identity::domain::UserId;
use crate::contexts::workflow::domain::WorkflowRunId;
use crate::contexts::workspace::domain::WorkspaceId;
use crate::shared::error::Result;

#[async_trait]
pub trait WorkflowRunRepository: Send + Sync {
    /// Looks up the workspace that a workflow run belongs to.
    ///
    /// # Arguments
    /// * `run_id` - Workflow run whose workspace is requested.
    ///
    /// # Returns
    /// `Some(workspace_id)` when the run exists, or `None` when it does not.
    ///
    /// # Errors
    /// Propagates storage/query failures.
    async fn find_workspace_id(&self, run_id: &WorkflowRunId) -> Result<Option<WorkspaceId>>;

    /// Lists workflow run IDs owned by a user with optional filters and cursor pagination.
    ///
    /// Runs are ordered newest-first; the cursor encodes the last `(created_at, id)` pair.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose runs are listed.
    /// * `workspace_id` - Optional workspace filter.
    /// * `status` - Optional run status filter.
    /// * `run_type` - Optional run type filter.
    /// * `limit` - Maximum page size.
    /// * `cursor` - Opaque cursor from a previous page, or `None` for the first page.
    ///
    /// # Returns
    /// The page of run IDs and the next-page cursor, if more results remain.
    ///
    /// # Errors
    /// Propagates storage/query failures.
    async fn list_user_run_ids(
        &self,
        user_id: &UserId,
        workspace_id: Option<&WorkspaceId>,
        status: Option<&str>,
        run_type: Option<&str>,
        limit: usize,
        cursor: Option<&str>,
    ) -> Result<(Vec<WorkflowRunId>, Option<String>)>;
}
