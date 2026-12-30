pub mod dtos;
pub mod oauth_dtos;
pub mod oauth_service;

use chrono::Utc;
use std::sync::Arc;
use validator::Validate;

use crate::contexts::identity::domain::{
    hasher::PasswordHasher,
    repository::{AuthSessionRepository, UserRepository},
    token::TokenService,
    AuthSession, Email, SessionId, User, UserId, UserStatus,
};
use crate::shared::error::{AppError, Result};
use dtos::{
    AuthResponseDto, Login2faRequestDto, LoginRequestDto, LoginResponseDto, RegisterRequestDto,
    TokenResponseDto, TotpSetupResponseDto, UserResponseDto,
};

pub struct IdentityService {
    user_repo: Arc<dyn UserRepository>,
    session_repo: Arc<dyn AuthSessionRepository>,
    hasher: Arc<dyn PasswordHasher>,
    token_service: TokenService,
}

impl IdentityService {
    /// Builds the identity service from its repository, hashing, and token
    /// collaborators. The service stores only the injected handles and performs
    /// no I/O here.
    ///
    /// # Arguments
    /// * `user_repo` - Persistence for user aggregates.
    /// * `session_repo` - Persistence for refresh-token sessions.
    /// * `hasher` - Password hashing/verification strategy.
    /// * `token_service` - JWT issuance and refresh-token helper.
    ///
    /// # Returns
    /// A service ready to handle registration, login, token refresh, and 2FA.
    pub fn new(
        user_repo: Arc<dyn UserRepository>,
        session_repo: Arc<dyn AuthSessionRepository>,
        hasher: Arc<dyn PasswordHasher>,
        token_service: TokenService,
    ) -> Self {
        Self {
            user_repo,
            session_repo,
            hasher,
            token_service,
        }
    }

    /// Registers a new member account, hashes the password, opens a session,
    /// and issues an access/refresh token pair.
    ///
    /// # Arguments
    /// * `dto` - Validated registration payload (email, password, name).
    /// * `user_agent` - Optional client user agent recorded on the session.
    /// * `ip_address` - Optional client IP recorded on the session.
    ///
    /// # Returns
    /// The created user plus a fresh access token and raw refresh token.
    ///
    /// # Errors
    /// Returns a validation error for malformed input, a conflict when the
    /// email is already registered, or a repository/hashing failure.
    pub async fn register(
        &self,
        dto: RegisterRequestDto,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<AuthResponseDto> {
        dto.validate()
            .map_err(|e| AppError::Validation(e.to_string()))?;

        let email = Email::new(dto.email)?;

        if self.user_repo.find_by_email(&email).await?.is_some() {
            return Err(AppError::Conflict(format!(
                "Email {} already registered",
                email.0
            )));
        }

        let password_hash = self.hasher.hash_password(&dto.password)?;
        let user = User::new(
            email,
            dto.name,
            password_hash,
            crate::contexts::identity::domain::UserRole::Member,
        )?;
        self.user_repo.save(&user).await?;

        let refresh_token = TokenService::generate_refresh_token();
        let refresh_hash = TokenService::hash_refresh_token(&refresh_token);

        let session = AuthSession::new(
            user.id.clone(),
            refresh_hash,
            self.token_service.refresh_ttl_seconds(),
            user_agent,
            ip_address,
        );
        self.session_repo.save(&session).await?;

        let access_token = self
            .token_service
            .generate_access_token(&user.id, &session.id)?;

        Ok(AuthResponseDto {
            user: user.into(),
            access_token,
            refresh_token,
        })
    }

    /// Authenticates an email/password pair. If the account has 2FA enabled the
    /// response carries only a short-lived temp token; otherwise a session and
    /// token pair are created.
    ///
    /// # Arguments
    /// * `dto` - Login credentials.
    /// * `user_agent` - Optional client user agent recorded on any new session.
    /// * `ip_address` - Optional client IP recorded on any new session.
    ///
    /// # Returns
    /// A login response containing either tokens or a 2FA challenge flag.
    ///
    /// # Errors
    /// Returns unauthorized for unknown/suspended accounts or bad passwords, and
    /// propagates token-generation and repository failures.
    pub async fn login(
        &self,
        dto: LoginRequestDto,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<LoginResponseDto> {
        dto.validate()
            .map_err(|e| AppError::Validation(e.to_string()))?;

        let email = Email::new(dto.email)?;
        let user = self
            .user_repo
            .find_by_email(&email)
            .await?
            .ok_or_else(|| AppError::Unauthorized("Invalid email or password".into()))?;

        if user.status != UserStatus::Active {
            return Err(AppError::Unauthorized("Account is suspended".into()));
        }

        let valid = self
            .hasher
            .verify_password(&dto.password, &user.password_hash)?;
        if !valid {
            return Err(AppError::Unauthorized("Invalid email or password".into()));
        }

        if user.totp_enabled {
            let temp_token = self.token_service.generate_temp_2fa_token(&user.id)?;
            return Ok(LoginResponseDto {
                user: None,
                access_token: None,
                refresh_token: None,
                requires_2fa: true,
                temp_token: Some(temp_token),
            });
        }

        let refresh_token = TokenService::generate_refresh_token();
        let refresh_hash = TokenService::hash_refresh_token(&refresh_token);

        let session = AuthSession::new(
            user.id.clone(),
            refresh_hash,
            self.token_service.refresh_ttl_seconds(),
            user_agent,
            ip_address,
        );
        self.session_repo.save(&session).await?;

        let access_token = self
            .token_service
            .generate_access_token(&user.id, &session.id)?;

        Ok(LoginResponseDto {
            user: Some(user.into()),
            access_token: Some(access_token),
            refresh_token: Some(refresh_token),
            requires_2fa: false,
            temp_token: None,
        })
    }

    /// Completes a 2FA login by validating the temp token and the submitted TOTP
    /// code, then opening a new session.
    ///
    /// # Arguments
    /// * `dto` - Temp token plus the current TOTP code.
    /// * `user_agent` - Optional client user agent recorded on the session.
    /// * `ip_address` - Optional client IP recorded on the session.
    ///
    /// # Returns
    /// The authenticated user and a fresh access/refresh token pair.
    ///
    /// # Errors
    /// Returns unauthorized for invalid/expired temp tokens, missing 2FA setup,
    /// or an incorrect code, and propagates repository failures.
    pub async fn login_2fa(
        &self,
        dto: Login2faRequestDto,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<AuthResponseDto> {
        let user_id = self.token_service.verify_temp_2fa_token(&dto.temp_token)?;
        let user = self
            .user_repo
            .find_by_id(&user_id)
            .await?
            .ok_or_else(|| AppError::Unauthorized("User not found".into()))?;

        if user.status != UserStatus::Active {
            return Err(AppError::Unauthorized("Account is suspended".into()));
        }

        let totp_secret = user
            .totp_secret
            .as_deref()
            .ok_or_else(|| AppError::Unauthorized("2FA not configured".into()))?;

        let secret = totp_rs::Secret::try_from_base32(totp_secret)
            .map_err(|e| AppError::Internal(format!("Invalid base32 secret: {e}")))?;

        let totp = totp_rs::Builder::new()
            .with_secret(secret.as_bytes().to_vec())
            .with_issuer(Some("Mensetsu"))
            .with_account_name(user.email.as_str())
            .build()
            .map_err(|e| AppError::Internal(format!("TOTP init error: {e}")))?;

        if totp.check_current(&dto.code).is_none() {
            return Err(AppError::Unauthorized(
                "Invalid 2FA authentication code".into(),
            ));
        }

        let refresh_token = TokenService::generate_refresh_token();
        let refresh_hash = TokenService::hash_refresh_token(&refresh_token);

        let session = AuthSession::new(
            user.id.clone(),
            refresh_hash,
            self.token_service.refresh_ttl_seconds(),
            user_agent,
            ip_address,
        );
        self.session_repo.save(&session).await?;

        let access_token = self
            .token_service
            .generate_access_token(&user.id, &session.id)?;

        Ok(AuthResponseDto {
            user: user.into(),
            access_token,
            refresh_token,
        })
    }

    /// Generates a new TOTP secret, persists it on the user (disabled until
    /// verified), and returns provisioning material for the authenticator app.
    ///
    /// # Arguments
    /// * `user_id` - User initiating 2FA enrollment.
    ///
    /// # Returns
    /// The base32 secret, a QR-code data URL, and the `otpauth://` URL.
    ///
    /// # Errors
    /// Returns not-found when the user is absent, or an internal error if TOTP
    /// or QR generation fails.
    pub async fn setup_totp(&self, user_id: &UserId) -> Result<TotpSetupResponseDto> {
        let mut user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::NotFound(format!("User {user_id} not found")))?;

        if user.totp_enabled {
            return Err(AppError::Conflict(
                "Two-factor authentication is already enabled; disable it before enrolling again".into(),
            ));
        }

        let secret = totp_rs::Secret::generate();
        let secret_str = secret.to_base32();

        let totp = totp_rs::Builder::new()
            .with_secret(secret.as_bytes().to_vec())
            .with_issuer(Some("Mensetsu"))
            .with_account_name(user.email.as_str())
            .build()
            .map_err(|e| AppError::Internal(format!("Failed to configure TOTP: {e}")))?;

        let qr_code_data_url = totp
            .to_qr_base64()
            .map_err(|e| AppError::Internal(format!("Failed to generate QR code: {e}")))?;
        let qr_code_data_url = format!("data:image/png;base64,{qr_code_data_url}");
        let otpauth_url = totp
            .to_url()
            .map_err(|e| AppError::Internal(format!("Failed to generate TOTP url: {e}")))?;

        user.totp_secret = Some(secret_str.clone());
        self.user_repo.save(&user).await?;

        Ok(TotpSetupResponseDto {
            secret: secret_str,
            qr_code_data_url,
            otpauth_url,
        })
    }

    /// Verifies a TOTP code against the user's stored secret and, on success,
    /// flips the account's 2FA flag on.
    ///
    /// # Arguments
    /// * `user_id` - User completing enrollment.
    /// * `code` - Current TOTP code from the authenticator app.
    ///
    /// # Returns
    /// The updated user representation with `totp_enabled` set.
    ///
    /// # Errors
    /// Returns not-found when the user is absent, validation when setup was not
    /// started, unauthorized for a wrong code, or internal errors for bad secrets.
    pub async fn verify_and_enable_totp(
        &self,
        user_id: &UserId,
        code: &str,
    ) -> Result<UserResponseDto> {
        let mut user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::NotFound(format!("User {user_id} not found")))?;

        let secret_str = user.totp_secret.as_deref().ok_or_else(|| {
            AppError::Validation("TOTP setup not initiated. Call setup first.".into())
        })?;

        let secret = totp_rs::Secret::try_from_base32(secret_str)
            .map_err(|e| AppError::Internal(format!("Invalid base32 secret: {e}")))?;

        let totp = totp_rs::Builder::new()
            .with_secret(secret.as_bytes().to_vec())
            .with_issuer(Some("Mensetsu"))
            .with_account_name(user.email.as_str())
            .build()
            .map_err(|e| AppError::Internal(format!("TOTP error: {e}")))?;

        if totp.check_current(code).is_none() {
            return Err(AppError::Unauthorized(
                "Invalid TOTP verification code".into(),
            ));
        }
        user.totp_enabled = true;
        user.updated_at = Utc::now();
        self.user_repo.save(&user).await?;
        Ok(user.into())
    }

    /// Disables 2FA after confirming a current TOTP code. If 2FA is already
    /// disabled the call is a no-op returning the user unchanged.
    ///
    /// # Arguments
    /// * `user_id` - User opting out of 2FA.
    /// * `code` - Current TOTP code proving ownership of the device.
    ///
    /// # Returns
    /// The user representation after clearing the TOTP secret and flag.
    ///
    /// # Errors
    /// Returns not-found for a missing user, unauthorized for a wrong code, and
    /// internal errors for a malformed stored secret.
    pub async fn disable_totp(&self, user_id: &UserId, code: &str) -> Result<UserResponseDto> {
        let mut user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::NotFound(format!("User {user_id} not found")))?;

        if !user.totp_enabled {
            return Ok(user.into());
        }

        let secret_str = user
            .totp_secret
            .as_deref()
            .ok_or_else(|| AppError::Validation("2FA secret missing".into()))?;

        let secret = totp_rs::Secret::try_from_base32(secret_str)
            .map_err(|e| AppError::Internal(format!("Invalid base32 secret: {e}")))?;

        let totp = totp_rs::Builder::new()
            .with_secret(secret.as_bytes().to_vec())
            .with_issuer(Some("Mensetsu"))
            .with_account_name(user.email.as_str())
            .build()
            .map_err(|e| AppError::Internal(format!("TOTP error: {e}")))?;

        if totp.check_current(code).is_none() {
            return Err(AppError::Unauthorized(
                "Invalid 2FA verification code".into(),
            ));
        }
        user.totp_enabled = false;
        user.totp_secret = None;
        user.updated_at = Utc::now();
        self.user_repo.save(&user).await?;

        Ok(user.into())
    }

    /// Rotates a refresh token: the presented token must match an active
    /// session, which is then re-keyed to a new refresh hash and expiry.
    ///
    /// # Arguments
    /// * `raw_refresh_token` - Opaque refresh token previously issued to the
    ///   client; only its hash is stored.
    ///
    /// # Returns
    /// A newly minted access token and the replacement refresh token.
    ///
    /// # Errors
    /// Returns unauthorized for unknown, expired, or revoked tokens and for
    /// suspended users; propagates repository failures.
    pub async fn refresh(&self, raw_refresh_token: &str) -> Result<TokenResponseDto> {
        let token_hash = TokenService::hash_refresh_token(raw_refresh_token);
        let session = self
            .session_repo
            .find_by_token_hash(&token_hash)
            .await?
            .ok_or_else(|| AppError::Unauthorized("Invalid or expired refresh token".into()))?;

        if !session.is_active() {
            return Err(AppError::Unauthorized("Session expired or revoked".into()));
        }

        let user = self
            .user_repo
            .find_by_id(&session.user_id)
            .await?
            .ok_or_else(|| AppError::Unauthorized("User not found".into()))?;

        if user.status != UserStatus::Active {
            return Err(AppError::Unauthorized("Account is suspended".into()));
        }

        let new_refresh_token = TokenService::generate_refresh_token();
        let new_refresh_hash = TokenService::hash_refresh_token(&new_refresh_token);
        let new_expires_at =
            Utc::now() + chrono::Duration::seconds(self.token_service.refresh_ttl_seconds());

        self.session_repo
            .update_token_hash(&session.id, &new_refresh_hash, new_expires_at)
            .await?;

        let access_token = self
            .token_service
            .generate_access_token(&user.id, &session.id)?;

        Ok(TokenResponseDto {
            access_token,
            refresh_token: new_refresh_token,
        })
    }

    /// Revokes a single session, invalidating its refresh token.
    ///
    /// # Arguments
    /// * `session_id` - Session to mark revoked.
    ///
    /// # Returns
    /// Nothing on success; the session record is flagged revoked.
    ///
    /// # Errors
    /// Propagates repository failures.
    pub async fn logout(&self, session_id: &SessionId) -> Result<()> {
        self.session_repo.revoke(session_id).await
    }

    /// Revokes every session belonging to a user, e.g. after a password reset.
    ///
    /// # Arguments
    /// * `user_id` - Owner whose sessions are all revoked.
    ///
    /// # Returns
    /// Nothing on success; matching session records are flagged revoked.
    ///
    /// # Errors
    /// Propagates repository failures.
    pub async fn logout_all(&self, user_id: &UserId) -> Result<()> {
        self.session_repo.revoke_all_for_user(user_id).await
    }

    /// Loads a user by id and maps it to the public response DTO.
    ///
    /// # Arguments
    /// * `user_id` - Identifier of the user to fetch.
    ///
    /// # Returns
    /// The user representation suitable for API responses.
    ///
    /// # Errors
    /// Returns not-found when no user has that id, or a repository error.
    pub async fn get_user_by_id(&self, user_id: &UserId) -> Result<UserResponseDto> {
        let user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::NotFound(format!("User {} not found", user_id.0)))?;

        Ok(user.into())
    }

    /// Exposes the token service so callers (e.g. auth middleware) can verify
    /// access tokens with the same keys and TTLs used at issuance.
    ///
    /// # Returns
    /// A borrowed reference to the configured token service.
    pub fn token_service(&self) -> &TokenService {
        &self.token_service
    }

    /// Exposes the session repository, used by higher layers that need session
    /// lookups without going through the service methods.
    ///
    /// # Returns
    /// A reference to the shared session repository handle.
    pub fn session_repo(&self) -> &Arc<dyn AuthSessionRepository> {
        &self.session_repo
    }
}
