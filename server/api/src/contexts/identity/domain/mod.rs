pub mod hasher;
pub mod oauth;
pub mod repository;
pub mod token;

use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use utoipa::ToSchema;
use uuid::Uuid;

use crate::shared::error::{AppError, Result};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash, ToSchema)]
pub struct UserId(pub String);

impl Default for UserId {
    /// Generates a fresh random UUID-based identifier, used when constructing
    /// a new user aggregate.
    ///
    /// # Returns
    /// A `UserId` wrapping a random v4 UUID string.
    fn default() -> Self {
        Self(Uuid::new_v4().to_string())
    }
}

impl std::fmt::Display for UserId {
    /// Formats the user identifier as its inner string.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// The formatter result.
    ///
    /// # Errors
    /// Propagates formatter write errors.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.0)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash, ToSchema)]
pub struct SessionId(pub String);

impl Default for SessionId {
    /// Generates a fresh random UUID-based identifier for a new session.
    ///
    /// # Returns
    /// A `SessionId` wrapping a random v4 UUID string.
    fn default() -> Self {
        Self(Uuid::new_v4().to_string())
    }
}

impl std::fmt::Display for SessionId {
    /// Formats the session identifier as its inner string.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// The formatter result.
    ///
    /// # Errors
    /// Propagates formatter write errors.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.0)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
pub struct Email(pub String);

impl Email {
    /// Parses and canonicalizes a raw email address by trimming surrounding
    /// whitespace and lowercasing it, then applying a lightweight shape check.
    ///
    /// # Arguments
    /// * `raw` - User-supplied email string.
    ///
    /// # Returns
    /// The normalized [`Email`] value object.
    ///
    /// # Errors
    /// Returns [`AppError::Validation`] if the address lacks `@`, a dot, or is
    /// shorter than five characters.
    pub fn new(raw: impl Into<String>) -> Result<Self> {
        let s = raw.into().trim().to_lowercase();
        if !s.contains('@') || !s.contains('.') || s.len() < 5 {
            return Err(AppError::Validation(format!("Invalid email address: {s}")));
        }
        Ok(Self(s))
    }

    /// Borrows the normalized email address as a string slice.
    ///
    /// # Returns
    /// The lowercased, trimmed address.
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl std::fmt::Display for Email {
    /// Formats the email address as its normalized inner string.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// The formatter result.
    ///
    /// # Errors
    /// Propagates formatter write errors.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.0)
    }
}

#[derive(Debug, Clone, Copy, Default, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum UserStatus {
    #[default]
    Active,
    Suspended,
}

impl std::fmt::Display for UserStatus {
    /// Renders the account status as its lowercase snake_case token.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// The formatter result.
    ///
    /// # Errors
    /// Propagates formatter write errors.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Active => write!(f, "active"),
            Self::Suspended => write!(f, "suspended"),
        }
    }
}

#[derive(Debug, Clone, Copy, Default, Serialize, Deserialize, PartialEq, Eq, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum UserRole {
    Admin,
    #[default]
    Member,
}

impl std::fmt::Display for UserRole {
    /// Renders the role as its lowercase snake_case token for persistence.
    ///
    /// # Arguments
    /// * `f` - Destination formatter.
    ///
    /// # Returns
    /// The formatter result.
    ///
    /// # Errors
    /// Propagates formatter write errors.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Admin => write!(f, "admin"),
            Self::Member => write!(f, "member"),
        }
    }
}
#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct User {
    pub id: UserId,
    pub email: String,
    pub name: String,
    #[serde(skip_serializing)]
    pub password_hash: String,
    pub status: UserStatus,
    pub role: UserRole,
    pub totp_enabled: bool,
    #[serde(skip_serializing)]
    pub totp_secret: Option<String>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

impl User {
    /// Builds a new active user with a generated id, trimmed non-empty name,
    /// and timestamps set to now. 2FA is disabled until explicitly enrolled.
    ///
    /// # Arguments
    /// * `email` - Already-validated email value object.
    /// * `name` - Display name; surrounding whitespace is trimmed.
    /// * `password_hash` - Encoded password hash (or OAuth-only marker).
    /// * `role` - Authorization role assigned at creation.
    ///
    /// # Returns
    /// The constructed [`User`] aggregate.
    ///
    /// # Errors
    /// Returns [`AppError::Validation`] when the trimmed name is empty.
    pub fn new(email: Email, name: String, password_hash: String, role: UserRole) -> Result<Self> {
        let trimmed_name = name.trim().to_string();
        if trimmed_name.is_empty() {
            return Err(AppError::Validation("Name cannot be empty".into()));
        }

        let now = Utc::now();
        Ok(Self {
            id: UserId::default(),
            email: email.0,
            name: trimmed_name,
            password_hash,
            status: UserStatus::Active,
            role,
            totp_enabled: false,
            totp_secret: None,
            created_at: now,
            updated_at: now,
        })
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthSession {
    pub id: SessionId,
    pub user_id: UserId,
    pub refresh_token_hash: String,
    pub user_agent: Option<String>,
    pub ip_address: Option<String>,
    pub expires_at: DateTime<Utc>,
    pub created_at: DateTime<Utc>,
    pub last_used_at: DateTime<Utc>,
    pub revoked: bool,
}

impl AuthSession {
    /// Creates a new session for a user, expiring `ttl_seconds` from now and
    /// recording optional client fingerprint metadata.
    ///
    /// # Arguments
    /// * `user_id` - Owner of the session.
    /// * `refresh_token_hash` - Hash of the session's refresh token.
    /// * `ttl_seconds` - Lifetime of the session in seconds.
    /// * `user_agent` - Optional client user agent.
    /// * `ip_address` - Optional client IP address.
    ///
    /// # Returns
    /// A non-revoked session with generated id and timestamps.
    pub fn new(
        user_id: UserId,
        refresh_token_hash: String,
        ttl_seconds: i64,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Self {
        let now = Utc::now();
        let expires_at = now + chrono::Duration::seconds(ttl_seconds);
        Self {
            id: SessionId::default(),
            user_id,
            refresh_token_hash,
            user_agent,
            ip_address,
            expires_at,
            created_at: now,
            last_used_at: now,
            revoked: false,
        }
    }

    /// Reports whether the session may still be used: not revoked and not past
    /// its expiry instant.
    ///
    /// # Returns
    /// `true` for a usable session, `false` if revoked or expired.
    pub fn is_active(&self) -> bool {
        !self.revoked && self.expires_at > Utc::now()
    }
}
