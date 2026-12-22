use crate::contexts::identity::domain::{
    oauth::{AuthHandoff, OAuthFlowState, OAuthProviderConfig, UserOAuthIdentity},
    AuthSession, Email, SessionId, User, UserId,
};
use crate::shared::error::Result;
use async_trait::async_trait;

#[async_trait]
pub trait UserRepository: Send + Sync {
    /// Looks up a user by their local identifier.
    ///
    /// # Arguments
    /// * `id` - User identifier.
    ///
    /// # Returns
    /// The user when found, `None` otherwise.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_id(&self, id: &UserId) -> Result<Option<User>>;
    /// Looks up a user by normalized email address.
    ///
    /// # Arguments
    /// * `email` - Email value object to match.
    ///
    /// # Returns
    /// The matching user, or `None` if unregistered.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_email(&self, email: &Email) -> Result<Option<User>>;
    /// Inserts or updates a user record.
    ///
    /// # Arguments
    /// * `user` - User aggregate to persist.
    ///
    /// # Returns
    /// Nothing on success; the stored record is replaced.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn save(&self, user: &User) -> Result<()>;
}

#[async_trait]
pub trait OAuthProviderRepository: Send + Sync {
    /// Finds a provider by its stable key.
    ///
    /// # Arguments
    /// * `provider_key` - Normalized provider key.
    ///
    /// # Returns
    /// The provider configuration when present.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_key(&self, provider_key: &str) -> Result<Option<OAuthProviderConfig>>;
    /// Lists every configured provider, enabled or not, for admin views.
    ///
    /// # Returns
    /// All provider configurations.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn list_all(&self) -> Result<Vec<OAuthProviderConfig>>;
    /// Lists only providers available to end users.
    ///
    /// # Returns
    /// Configurations whose `is_enabled` flag is set.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn list_enabled(&self) -> Result<Vec<OAuthProviderConfig>>;
    /// Inserts or updates a provider configuration.
    ///
    /// # Arguments
    /// * `provider` - Configuration to persist.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn save(&self, provider: &OAuthProviderConfig) -> Result<()>;
    /// Deletes a provider by key.
    ///
    /// # Arguments
    /// * `provider_key` - Key to delete.
    ///
    /// # Returns
    /// `true` if a record was removed, `false` if none existed.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn delete(&self, provider_key: &str) -> Result<bool>;
}

#[async_trait]
pub trait UserOAuthIdentityRepository: Send + Sync {
    /// Finds the link for a provider subject, used to resolve logins.
    ///
    /// # Arguments
    /// * `provider_key` - Provider key of the link.
    /// * `provider_user_id` - Stable subject identifier from the provider.
    ///
    /// # Returns
    /// The matching identity, if linked.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_provider_subject(
        &self,
        provider_key: &str,
        provider_user_id: &str,
    ) -> Result<Option<UserOAuthIdentity>>;
    /// Finds a linked identity by its local record id.
    ///
    /// # Arguments
    /// * `id` - Identity record identifier.
    ///
    /// # Returns
    /// The identity when present.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_id(&self, id: &str) -> Result<Option<UserOAuthIdentity>>;
    /// Lists all provider links owned by a user.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the links.
    ///
    /// # Returns
    /// The user's linked identities, oldest first.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn list_for_user(&self, user_id: &UserId) -> Result<Vec<UserOAuthIdentity>>;
    /// Counts how many provider links a user has, used to prevent removing
    /// their last sign-in method.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the links.
    ///
    /// # Returns
    /// The number of linked identities (zero when none).
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn count_for_user(&self, user_id: &UserId) -> Result<usize>;
    /// Inserts or updates a user-provider link.
    ///
    /// # Arguments
    /// * `identity` - Link to persist.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend failures, including uniqueness conflicts.
    async fn save(&self, identity: &UserOAuthIdentity) -> Result<()>;
    /// Updates the link's last-login timestamp to now.
    ///
    /// # Arguments
    /// * `id` - Identity record identifier.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn touch_last_login(&self, id: &str) -> Result<()>;
    /// Deletes a user-provider link.
    ///
    /// # Arguments
    /// * `id` - Identity record identifier.
    ///
    /// # Returns
    /// `true` if a link was removed, `false` if none existed.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn delete(&self, id: &str) -> Result<bool>;
}

#[async_trait]
pub trait OAuthFlowRepository: Send + Sync {
    /// Persists a pending authorization flow keyed by its record id.
    ///
    /// # Arguments
    /// * `flow` - Flow state to store.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn save(&self, flow: &OAuthFlowState) -> Result<()>;
    /// Atomically consumes the flow. Returns `None` when the state is unknown,
    /// already used, or expired.
    ///
    /// # Arguments
    /// * `state` - Opaque state token from the callback.
    ///
    /// # Returns
    /// The flow state exactly once, before it is marked used.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn consume(&self, state: &str) -> Result<Option<OAuthFlowState>>;
}

#[async_trait]
pub trait AuthHandoffRepository: Send + Sync {
    /// Persists a one-use handoff keyed by its record id.
    ///
    /// # Arguments
    /// * `handoff` - Handoff to store.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn save(&self, handoff: &AuthHandoff) -> Result<()>;
    /// Atomically consumes the one-use exchange code.
    ///
    /// # Arguments
    /// * `code_hash` - SHA-256 hash of the presented exchange code.
    ///
    /// # Returns
    /// The handoff payload once, or `None` if unknown, used, or expired.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn consume_by_hash(&self, code_hash: &str) -> Result<Option<AuthHandoff>>;
}

#[async_trait]
pub trait AuthSessionRepository: Send + Sync {
    /// Looks up a session by its identifier.
    ///
    /// # Arguments
    /// * `id` - Session identifier.
    ///
    /// # Returns
    /// The session when found.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_id(&self, id: &SessionId) -> Result<Option<AuthSession>>;
    /// Finds a non-revoked session by refresh-token hash, used for rotation.
    ///
    /// # Arguments
    /// * `token_hash` - Hash of the presented refresh token.
    ///
    /// # Returns
    /// The matching active session, if any.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn find_by_token_hash(&self, token_hash: &str) -> Result<Option<AuthSession>>;
    /// Inserts or updates a session record.
    ///
    /// # Arguments
    /// * `session` - Session to persist.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn save(&self, session: &AuthSession) -> Result<()>;
    /// Marks a single session revoked, invalidating its refresh token.
    ///
    /// # Arguments
    /// * `id` - Session identifier.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn revoke(&self, id: &SessionId) -> Result<()>;
    /// Marks every session of a user revoked.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the sessions.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn revoke_all_for_user(&self, user_id: &UserId) -> Result<()>;
    /// Rotates the stored refresh-token hash and expiry for a session.
    ///
    /// # Arguments
    /// * `id` - Session identifier.
    /// * `new_token_hash` - Hash of the replacement refresh token.
    /// * `new_expires_at` - New session expiry instant.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Propagates backend/storage failures.
    async fn update_token_hash(
        &self,
        id: &SessionId,
        new_token_hash: &str,
        new_expires_at: chrono::DateTime<chrono::Utc>,
    ) -> Result<()>;
}
