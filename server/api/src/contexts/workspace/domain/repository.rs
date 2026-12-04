use crate::contexts::identity::domain::UserId;
use crate::contexts::workspace::domain::{Workspace, WorkspaceId};
use crate::shared::error::Result;
use async_trait::async_trait;

#[async_trait]
pub trait WorkspaceRepository: Send + Sync {
    /// Fetches a workspace by identifier.
    ///
    /// # Arguments
    /// * `id` - Workspace identifier.
    ///
    /// # Returns
    /// `Some(workspace)` when it exists, otherwise `None`.
    ///
    /// # Errors
    /// Propagates storage/deserialization failures.
    async fn find_by_id(&self, id: &WorkspaceId) -> Result<Option<Workspace>>;
    /// Lists a user's workspaces newest-first with search, status filtering and cursor pagination.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are listed.
    /// * `cursor` - Opaque cursor (workspace ID) from the previous page.
    /// * `cursor_timestamp` - Sort-key timestamp paired with `cursor`.
    /// * `limit` - Maximum page size.
    /// * `query` - Optional case-insensitive match on company or role.
    /// * `status` - Optional status filter.
    ///
    /// # Returns
    /// The page of workspaces, the next-page cursor when more remain, and the total
    /// number of matching workspaces.
    ///
    /// # Errors
    /// Propagates storage/query failures.
    async fn find_by_user_id(
        &self,
        user_id: &UserId,
        cursor: Option<&str>,
        cursor_timestamp: Option<&str>,
        limit: usize,
        query: Option<&str>,
        status: Option<&str>,
    ) -> Result<(Vec<Workspace>, Option<String>, u64)>;
    /// Counts a user's workspaces grouped by status.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose workspaces are counted.
    ///
    /// # Returns
    /// Pairs of `(status, count)`; statuses with no workspaces are absent.
    ///
    /// # Errors
    /// Propagates storage/query failures.
    async fn count_by_user_id(&self, user_id: &UserId) -> Result<Vec<(String, u64)>>;
    /// Inserts or updates a workspace, keyed by its identifier.
    ///
    /// # Arguments
    /// * `workspace` - Workspace state to persist.
    ///
    /// # Returns
    /// `Ok(())` once the upsert completes.
    ///
    /// # Errors
    /// Propagates storage/serialization failures.
    async fn save(&self, workspace: &Workspace) -> Result<()>;
    /// Updates only the pipeline phase, derived status, and progress percentage.
    ///
    /// # Arguments
    /// * `id` - Workspace being updated.
    /// * `phase` - New pipeline phase; also determines the stored status.
    /// * `percent` - Completion percentage in `0..=100`.
    ///
    /// # Returns
    /// `Ok(())` once the update is applied.
    ///
    /// # Errors
    /// Propagates storage/update failures.
    async fn update_progress(
        &self,
        id: &WorkspaceId,
        phase: crate::contexts::workspace::domain::PipelinePhase,
        percent: u8,
    ) -> Result<()>;
}
