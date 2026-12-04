use std::sync::Arc;

use chrono::Utc;
use subtle::ConstantTimeEq;

use crate::contexts::identity::application::dtos::UserResponseDto;
use crate::contexts::identity::application::oauth_dtos::{
    OAuthExchangeResponseDto, OAuthIdentityDto, OAuthProviderAdminDto, OAuthProviderSummaryDto,
    OAuthProviderUpsertRequestDto,
};
use crate::contexts::identity::domain::oauth::{
    claim_bool, claim_string, generate_code_verifier, generate_handoff_code, hash_handoff_code,
    optional_trimmed, sanitize_display_name, validate_redirect_uri, AuthHandoff, ExternalIdentity,
    OAuthFlowPurpose, OAuthFlowState, OAuthIntent, OAuthProviderConfig, OAuthProviderType,
    UserOAuthIdentity, OAUTH_ONLY_PASSWORD_MARKER,
};
use crate::contexts::identity::domain::repository::{
    AuthHandoffRepository, AuthSessionRepository, OAuthFlowRepository, OAuthProviderRepository,
    UserOAuthIdentityRepository, UserRepository,
};
use crate::contexts::identity::domain::{
    token::TokenService, AuthSession, Email, User, UserId, UserStatus,
};
use crate::contexts::identity::infrastructure::oauth_http::{
    OAuthProviderClient, ResolvedOAuthEndpoints, TokenEndpointResponse,
};
use crate::shared::encryption::CryptoService;
use crate::shared::error::{AppError, Result};

pub struct AuthorizationStart {
    pub authorization_url: String,
    pub state: String,
    pub expires_in_seconds: i64,
}

pub struct CallbackRedirect {
    pub location: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CallbackErrorCode {
    Denied,
    StateInvalid,
    EmailUnverified,
    AccountExists,
    LastSignInMethod,
    OAuthFailed,
}

impl CallbackErrorCode {
    /// Returns the stable query-string token for the error, safe to expose to
    /// the browser.
    ///
    /// # Returns
    /// A short snake_case error code.
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Denied => "oauth_denied",
            Self::StateInvalid => "state_invalid",
            Self::EmailUnverified => "email_unverified",
            Self::AccountExists => "account_exists",
            Self::LastSignInMethod => "last_sign_in_method",
            Self::OAuthFailed => "oauth_failed",
        }
    }
}

pub struct OAuthService {
    provider_repo: Arc<dyn OAuthProviderRepository>,
    identity_repo: Arc<dyn UserOAuthIdentityRepository>,
    flow_repo: Arc<dyn OAuthFlowRepository>,
    handoff_repo: Arc<dyn AuthHandoffRepository>,
    user_repo: Arc<dyn UserRepository>,
    session_repo: Arc<dyn AuthSessionRepository>,
    token_service: TokenService,
    crypto: CryptoService,
    provider_client: Arc<dyn OAuthProviderClient>,
    state_ttl_seconds: i64,
    handoff_ttl_seconds: i64,
    web_callback_url: Option<String>,
}

impl OAuthService {
    /// Assembles the OAuth orchestration service from its stores, crypto, HTTP
    /// client, and TTL/redirect configuration. Performs no I/O.
    ///
    /// # Arguments
    /// * `provider_repo` - Configured provider storage.
    /// * `identity_repo` - User-provider link storage.
    /// * `flow_repo` - Pending authorization flow storage.
    /// * `handoff_repo` - One-use exchange handoff storage.
    /// * `user_repo` - Local user storage.
    /// * `session_repo` - Auth session storage.
    /// * `token_service` - JWT and refresh-token helper.
    /// * `crypto` - Symmetric encryption for secrets and payloads.
    /// * `provider_client` - Outbound provider HTTP surface.
    /// * `state_ttl_seconds` - Authorization flow lifetime.
    /// * `handoff_ttl_seconds` - Exchange handoff lifetime.
    /// * `web_callback_url` - BFF URL receiving browser callbacks.
    ///
    /// # Returns
    /// A configured OAuth service.
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        provider_repo: Arc<dyn OAuthProviderRepository>,
        identity_repo: Arc<dyn UserOAuthIdentityRepository>,
        flow_repo: Arc<dyn OAuthFlowRepository>,
        handoff_repo: Arc<dyn AuthHandoffRepository>,
        user_repo: Arc<dyn UserRepository>,
        session_repo: Arc<dyn AuthSessionRepository>,
        token_service: TokenService,
        crypto: CryptoService,
        provider_client: Arc<dyn OAuthProviderClient>,
        state_ttl_seconds: i64,
        handoff_ttl_seconds: i64,
        web_callback_url: Option<String>,
    ) -> Self {
        Self {
            provider_repo,
            identity_repo,
            flow_repo,
            handoff_repo,
            user_repo,
            session_repo,
            token_service,
            crypto,
            provider_client,
            state_ttl_seconds,
            handoff_ttl_seconds,
            web_callback_url,
        }
    }

    /// Lists enabled providers in the minimal shape shown on the login page.
    ///
    /// # Returns
    /// Summary DTOs for each enabled provider.
    ///
    /// # Errors
    /// Propagates repository failures.
    pub async fn list_public_providers(&self) -> Result<Vec<OAuthProviderSummaryDto>> {
        Ok(self
            .provider_repo
            .list_enabled()
            .await?
            .into_iter()
            .map(|provider| OAuthProviderSummaryDto {
                provider_key: provider.provider_key,
                name: provider.name,
                provider_type: provider.provider_type,
            })
            .collect())
    }

    /// Starts an OAuth login flow by building the provider authorization URL
    /// and persisting the pending state.
    ///
    /// # Arguments
    /// * `provider_key` - Key of the provider to authenticate with.
    ///
    /// # Returns
    /// The authorization URL, state token, and its lifetime.
    ///
    /// # Errors
    /// Returns not-found for unknown/disabled providers and validation or
    /// external errors if endpoints cannot be resolved.
    pub async fn begin_login(&self, provider_key: &str) -> Result<AuthorizationStart> {
        self.begin_flow(provider_key, OAuthIntent::Login, None)
            .await
    }

    /// Starts an OAuth link flow for an already-authenticated user.
    ///
    /// # Arguments
    /// * `provider_key` - Provider to link.
    /// * `user_id` - Authenticated user the identity will be attached to.
    ///
    /// # Returns
    /// The authorization URL, state token, and its lifetime.
    ///
    /// # Errors
    /// Returns not-found for unknown/disabled providers, unauthorized if no
    /// user id is supplied, and endpoint/validation failures.
    pub async fn begin_link(
        &self,
        provider_key: &str,
        user_id: &UserId,
    ) -> Result<AuthorizationStart> {
        self.begin_flow(provider_key, OAuthIntent::Link, Some(user_id.clone()))
            .await
    }

    /// Shared implementation for login and link starts: resolves endpoints,
    /// generates PKCE/nonce material, persists the flow, and assembles the
    /// authorization URL with its query parameters.
    ///
    /// # Arguments
    /// * `provider_key` - Provider to authorize against.
    /// * `intent` - Whether this is a login or link flow.
    /// * `link_user_id` - User being linked for link flows.
    ///
    /// # Returns
    /// The authorization URL, state token, and state TTL.
    ///
    /// # Errors
    /// Returns not-found/unauthorized for invalid preconditions, validation
    /// errors for bad redirects, and external errors from discovery.
    async fn begin_flow(
        &self,
        provider_key: &str,
        intent: OAuthIntent,
        link_user_id: Option<UserId>,
    ) -> Result<AuthorizationStart> {
        let provider = self.require_enabled_provider(provider_key).await?;
        if matches!(intent, OAuthIntent::Link) && link_user_id.is_none() {
            return Err(AppError::Unauthorized(
                "Linking requires an authenticated user".into(),
            ));
        }

        validate_redirect_uri(&provider.redirect_uri)?;
        let endpoints = self.provider_client.resolve_endpoints(&provider).await?;

        let verifier = generate_code_verifier();
        let challenge = crate::contexts::identity::domain::oauth::code_challenge_s256(&verifier);
        let encrypted_verifier = self.crypto.encrypt(&verifier)?;
        let nonce = if provider.is_oidc() {
            Some(crate::contexts::identity::domain::oauth::generate_state_token())
        } else {
            None
        };

        let flow = OAuthFlowState::new(
            provider.provider_key.clone(),
            intent.into(),
            link_user_id,
            encrypted_verifier,
            nonce.clone(),
            provider.redirect_uri.clone(),
            self.state_ttl_seconds,
        );

        let mut url = reqwest::Url::parse(&endpoints.authorization_endpoint)
            .map_err(|_| AppError::Validation("authorization_endpoint is invalid".into()))?;
        {
            let mut query = url.query_pairs_mut();
            query.append_pair("response_type", "code");
            query.append_pair("client_id", &provider.client_id);
            query.append_pair("redirect_uri", &provider.redirect_uri);
            query.append_pair("scope", &provider.scopes.join(" "));
            query.append_pair("state", &flow.state);
            query.append_pair("code_challenge", &challenge);
            query.append_pair("code_challenge_method", "S256");
            if let Some(nonce) = &nonce {
                query.append_pair("nonce", nonce);
            }
        }

        self.flow_repo.save(&flow).await?;

        Ok(AuthorizationStart {
            authorization_url: url.to_string(),
            state: flow.state,
            expires_in_seconds: self.state_ttl_seconds,
        })
    }

    /// Handles the provider's browser callback. Returns a redirect to the web
    /// BFF carrying either a single-use exchange code or a stable error code.
    /// Access tokens and API JWTs are never placed in the URL.
    ///
    /// # Arguments
    /// * `code` - Authorization code returned by the provider.
    /// * `state` - State token echoed by the provider.
    /// * `provider_error` - Provider-reported error such as `access_denied`.
    /// * `state_cookie` - State previously stored in the browser cookie, bound
    ///   and compared in constant time for login flows.
    /// * `user_agent` - Optional client user agent for any new session.
    /// * `ip_address` - Optional client IP for any new session.
    ///
    /// # Returns
    /// A redirect location to the web BFF, never containing tokens.
    ///
    /// # Errors
    /// Returns internal errors for unserializable payloads or infrastructure
    /// failures; user-facing rejections become error redirects instead.
    pub async fn handle_callback(
        &self,
        code: Option<&str>,
        state: Option<&str>,
        provider_error: Option<&str>,
        state_cookie: Option<&str>,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<CallbackRedirect> {
        let state = match state {
            Some(state) if !state.is_empty() => state,
            _ => return self.error_redirect(CallbackErrorCode::StateInvalid),
        };

        let flow = match self.flow_repo.consume(state).await? {
            Some(flow) => flow,
            None => return self.error_redirect(CallbackErrorCode::StateInvalid),
        };

        if flow.provider_key.is_empty() {
            return self.error_redirect(CallbackErrorCode::StateInvalid);
        }

        if flow.purpose == OAuthFlowPurpose::Login {
            let cookie = match state_cookie {
                Some(cookie) if !cookie.is_empty() => cookie,
                _ => return self.error_redirect(CallbackErrorCode::StateInvalid),
            };
            if !constant_time_eq(cookie, state) {
                return self.error_redirect(CallbackErrorCode::StateInvalid);
            }
        }

        if let Some(error) = provider_error.filter(|error| !error.is_empty()) {
            let code = if error == "access_denied" {
                CallbackErrorCode::Denied
            } else {
                CallbackErrorCode::OAuthFailed
            };
            return self.error_redirect(code);
        }

        let code = match code.filter(|code| !code.is_empty()) {
            Some(code) => code,
            None => return self.error_redirect(CallbackErrorCode::OAuthFailed),
        };

        let provider = match self.provider_repo.find_by_key(&flow.provider_key).await? {
            Some(provider) if provider.is_enabled => provider,
            _ => return self.error_redirect(CallbackErrorCode::OAuthFailed),
        };

        let (payload, user_id) = match self
            .complete_callback(&provider, &flow, code, user_agent, ip_address)
            .await
        {
            Ok(result) => result,
            Err(error) => {
                if let Some(code) = callback_error_code(&error) {
                    tracing::warn!(
                        provider = %provider.provider_key,
                        error = %error,
                        "OAuth callback rejected"
                    );
                    return self.error_redirect(code);
                }
                return Err(error);
            }
        };

        let handoff_code = generate_handoff_code();
        let serialized = serde_json::to_vec(&payload)
            .map_err(|e| AppError::Internal(format!("Failed to serialize auth handoff: {e}")))?;
        let encrypted_payload = self.crypto.encrypt(
            std::str::from_utf8(&serialized)
                .map_err(|_| AppError::Internal("Auth handoff encoding failed".into()))?,
        )?;
        let handoff = AuthHandoff::new(
            user_id,
            hash_handoff_code(&handoff_code),
            encrypted_payload,
            self.handoff_ttl_seconds,
        );
        self.handoff_repo.save(&handoff).await?;

        let mut redirect = self.web_callback_url()?;
        redirect
            .query_pairs_mut()
            .append_pair("code", &handoff_code);
        Ok(CallbackRedirect {
            location: redirect.to_string(),
        })
    }

    /// Exchanges the authorization code for tokens, resolves the external
    /// identity, and then either links it or logs the user in.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration used for the exchange.
    /// * `flow` - Consumed flow state holding redirect URI and nonce.
    /// * `code` - Provider authorization code.
    /// * `user_agent` - Optional client user agent for new sessions.
    /// * `ip_address` - Optional client IP for new sessions.
    ///
    /// # Returns
    /// The exchange payload plus the resolved user id.
    ///
    /// # Errors
    /// Returns external/unauthorized errors for token or identity failures and
    /// propagates repository errors.
    async fn complete_callback(
        &self,
        provider: &OAuthProviderConfig,
        flow: &OAuthFlowState,
        code: &str,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<(OAuthExchangeResponseDto, UserId)> {
        let verifier = self.crypto.decrypt(&flow.encrypted_code_verifier)?;
        let client_secret = self.crypto.decrypt(&provider.encrypted_client_secret)?;
        let endpoints = self.provider_client.resolve_endpoints(provider).await?;
        let token_response = self
            .provider_client
            .exchange_code(
                provider,
                &client_secret,
                &endpoints,
                code,
                &verifier,
                &flow.redirect_uri,
            )
            .await?;

        let external = self
            .external_identity(provider, &endpoints, &token_response, flow.nonce.as_deref())
            .await?;

        match flow.purpose {
            OAuthFlowPurpose::Link => {
                let link_user_id = flow
                    .link_user_id
                    .clone()
                    .ok_or_else(|| AppError::Unauthorized("OAuth link state has no user".into()))?;
                let identity = self
                    .finish_link(&link_user_id, &provider.provider_key, external)
                    .await?;
                Ok((
                    OAuthExchangeResponseDto {
                        user: None,
                        access_token: None,
                        refresh_token: None,
                        requires_2fa: false,
                        temp_token: None,
                        linked_identity: Some(identity),
                    },
                    link_user_id,
                ))
            }
            OAuthFlowPurpose::Login => {
                self.finish_login(&provider.provider_key, external, user_agent, ip_address)
                    .await
            }
        }
    }

    /// Extracts a normalized external identity from provider responses,
    /// branching by OIDC, GitHub, Facebook, and generic OAuth2 claim shapes.
    /// Validates that OIDC userinfo and ID-token subjects agree.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration and claim mappings.
    /// * `endpoints` - Resolved endpoints for userinfo calls.
    /// * `token_response` - Token exchange result, including any ID token.
    /// * `nonce` - Expected nonce for OIDC ID-token validation.
    ///
    /// # Returns
    /// The subject, email, verification flag, and sanitized display name.
    ///
    /// # Errors
    /// Returns external or unauthorized errors when required claims are missing,
    /// ID-token validation fails, or subjects disagree.
    async fn external_identity(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        token_response: &TokenEndpointResponse,
        nonce: Option<&str>,
    ) -> Result<ExternalIdentity> {
        if provider.is_oidc() {
            let id_token = token_response.id_token.as_deref().ok_or_else(|| {
                AppError::ExternalService("OIDC token response did not include an ID token".into())
            })?;
            let nonce = nonce
                .ok_or_else(|| AppError::Unauthorized("OIDC flow is missing its nonce".into()))?;
            let validated = self
                .provider_client
                .validate_id_token(provider, endpoints, id_token, nonce)
                .await?;
            let userinfo = self
                .provider_client
                .fetch_userinfo(provider, endpoints, &token_response.access_token)
                .await?;

            let userinfo_subject = userinfo
                .get("sub")
                .and_then(serde_json::Value::as_str)
                .ok_or_else(|| {
                    AppError::ExternalService("OIDC userinfo did not include a subject".into())
                })?;
            if userinfo_subject != validated.subject {
                return Err(AppError::Unauthorized(
                    "OIDC userinfo subject does not match the ID token".into(),
                ));
            }

            let email_claim = provider.email_claim.as_deref().unwrap_or("email");
            let name_claim = provider.name_claim.as_deref().unwrap_or("name");
            let verified_claim = provider
                .email_verified_claim
                .as_deref()
                .unwrap_or("email_verified");

            let email = validated
                .email
                .or_else(|| claim_string(userinfo.get(email_claim)))
                .map(|email| email.trim().to_lowercase())
                .filter(|email| !email.is_empty());
            let email_verified =
                validated.email_verified || claim_bool(userinfo.get(verified_claim), false);

            return Ok(ExternalIdentity {
                subject: validated.subject,
                email,
                email_verified,
                display_name: sanitize_display_name(
                    validated
                        .display_name
                        .or_else(|| claim_string(userinfo.get(name_claim))),
                ),
            });
        }

        let userinfo = self
            .provider_client
            .fetch_userinfo(provider, endpoints, &token_response.access_token)
            .await?;

        match provider.provider_type {
            OAuthProviderType::Github => {
                let subject = claim_string(userinfo.get("id"))
                    .ok_or_else(|| AppError::ExternalService("GitHub response had no id".into()))?;
                let profile_email = userinfo
                    .get("email")
                    .and_then(serde_json::Value::as_str)
                    .map(|email| email.trim().to_lowercase())
                    .filter(|email| !email.is_empty());

                let mut verified_email = None;
                if let Ok(emails) = self
                    .provider_client
                    .fetch_github_emails(endpoints, &token_response.access_token)
                    .await
                {
                    let selected = emails
                        .iter()
                        .find(|entry| {
                            entry.get("primary").and_then(serde_json::Value::as_bool) == Some(true)
                                && entry.get("verified").and_then(serde_json::Value::as_bool)
                                    == Some(true)
                        })
                        .or_else(|| {
                            emails.iter().find(|entry| {
                                entry.get("verified").and_then(serde_json::Value::as_bool)
                                    == Some(true)
                            })
                        });
                    verified_email = selected
                        .and_then(|entry| entry.get("email"))
                        .and_then(serde_json::Value::as_str)
                        .map(|email| email.trim().to_lowercase())
                        .filter(|email| !email.is_empty());
                }

                let (email, email_verified) = match verified_email {
                    Some(email) => (Some(email), true),
                    None => (profile_email, false),
                };

                return Ok(ExternalIdentity {
                    subject,
                    email,
                    email_verified,
                    display_name: sanitize_display_name(
                        claim_string(
                            userinfo.get(provider.name_claim.as_deref().unwrap_or("name")),
                        )
                        .or_else(|| claim_string(userinfo.get("login"))),
                    ),
                });
            }
            OAuthProviderType::Facebook => {
                let subject = claim_string(userinfo.get("id")).ok_or_else(|| {
                    AppError::ExternalService("Facebook response had no id".into())
                })?;
                let email =
                    claim_string(userinfo.get(provider.email_claim.as_deref().unwrap_or("email")))
                        .map(|email| email.trim().to_lowercase())
                        .filter(|email| !email.is_empty());
                // Facebook only returns confirmed primary email addresses.
                return Ok(ExternalIdentity {
                    subject,
                    email_verified: email.is_some(),
                    email,
                    display_name: sanitize_display_name(claim_string(
                        userinfo.get(provider.name_claim.as_deref().unwrap_or("name")),
                    )),
                });
            }
            _ => {
                let subject_claim = provider.subject_claim.as_deref().unwrap_or("id");
                let subject = claim_string(userinfo.get(subject_claim)).ok_or_else(|| {
                    AppError::ExternalService("OAuth2 userinfo had no subject claim".into())
                })?;
                let email =
                    claim_string(userinfo.get(provider.email_claim.as_deref().unwrap_or("email")))
                        .map(|email| email.trim().to_lowercase())
                        .filter(|email| !email.is_empty());
                let email_verified = provider
                    .email_verified_claim
                    .as_deref()
                    .map(|claim| claim_bool(userinfo.get(claim), false))
                    .unwrap_or(false);
                return Ok(ExternalIdentity {
                    subject,
                    email,
                    email_verified,
                    display_name: sanitize_display_name(claim_string(
                        userinfo.get(provider.name_claim.as_deref().unwrap_or("name")),
                    )),
                });
            }
        }
    }

    /// Links an external identity to an active user, reusing an existing link
    /// to the same user and rejecting links owned by other users.
    ///
    /// # Arguments
    /// * `user_id` - User initiating the link.
    /// * `provider_key` - Provider being linked.
    /// * `external` - Identity resolved from the provider.
    ///
    /// # Returns
    /// The created or refreshed link DTO.
    ///
    /// # Errors
    /// Returns unauthorized for missing/suspended users, conflict when the
    /// provider account belongs to someone else, and repository failures.
    async fn finish_link(
        &self,
        user_id: &UserId,
        provider_key: &str,
        external: ExternalIdentity,
    ) -> Result<OAuthIdentityDto> {
        let user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::Unauthorized("User not found".into()))?;
        if user.status != UserStatus::Active {
            return Err(AppError::Unauthorized("Account is suspended".into()));
        }

        if let Some(existing) = self
            .identity_repo
            .find_by_provider_subject(provider_key, &external.subject)
            .await?
        {
            if existing.user_id != *user_id {
                return Err(AppError::Conflict(
                    "This provider account is linked to another user".into(),
                ));
            }
            self.identity_repo.touch_last_login(&existing.id).await?;
            let mut existing = existing;
            existing.last_login_at = Utc::now();
            return Ok(existing.into());
        }

        let identity = UserOAuthIdentity::new(
            user_id.clone(),
            provider_key.to_string(),
            external.subject,
            external.email,
            external.email_verified,
            external.display_name,
        );
        self.identity_repo.save(&identity).await?;
        Ok(identity.into())
    }

    /// Resolves or provisions the local user for an external identity, then
    /// opens a session (or returns a 2FA challenge for 2FA-enabled users).
    ///
    /// # Arguments
    /// * `provider_key` - Provider that authenticated the user.
    /// * `external` - Identity resolved from the provider.
    /// * `user_agent` - Optional client user agent for the session.
    /// * `ip_address` - Optional client IP for the session.
    ///
    /// # Returns
    /// The exchange response and the local user id.
    ///
    /// # Errors
    /// Returns unauthorized for suspended users or invalid subjects, forbidden
    /// for unverified/missing emails, conflict when the email already exists,
    /// and repository or token failures.
    async fn finish_login(
        &self,
        provider_key: &str,
        external: ExternalIdentity,
        user_agent: Option<String>,
        ip_address: Option<String>,
    ) -> Result<(OAuthExchangeResponseDto, UserId)> {
        if external.subject.trim().is_empty() {
            return Err(AppError::Unauthorized(
                "Provider did not return a stable subject".into(),
            ));
        }

        let user = if let Some(identity) = self
            .identity_repo
            .find_by_provider_subject(provider_key, &external.subject)
            .await?
        {
            let user = self
                .user_repo
                .find_by_id(&identity.user_id)
                .await?
                .ok_or_else(|| AppError::Unauthorized("Linked user not found".into()))?;
            self.identity_repo.touch_last_login(&identity.id).await?;
            user
        } else {
            // Never auto-link by email. A verified email is required to create
            // a fresh account; an existing email requires explicit linking.
            let email_raw = external.email.clone().ok_or_else(|| {
                AppError::Forbidden("Provider did not return an email address".into())
            })?;
            if !external.email_verified {
                return Err(AppError::Forbidden("Provider email is not verified".into()));
            }
            let email = Email::new(email_raw)?;
            if self.user_repo.find_by_email(&email).await?.is_some() {
                return Err(AppError::Conflict(
                    "An account with this email already exists; sign in and link this provider"
                        .into(),
                ));
            }

            let name = external.display_name.clone().unwrap_or_else(|| {
                email
                    .as_str()
                    .split('@')
                    .next()
                    .unwrap_or("Member")
                    .to_string()
            });
            let user = User::new(
                email,
                name,
                OAUTH_ONLY_PASSWORD_MARKER.to_string(),
                crate::contexts::identity::domain::UserRole::Member,
            )?;
            self.user_repo.save(&user).await?;

            let identity = UserOAuthIdentity::new(
                user.id.clone(),
                provider_key.to_string(),
                external.subject.clone(),
                external.email.clone(),
                external.email_verified,
                external.display_name.clone(),
            );
            self.identity_repo.save(&identity).await?;
            user
        };

        if user.status != UserStatus::Active {
            return Err(AppError::Unauthorized("Account is suspended".into()));
        }

        if user.totp_enabled {
            let temp_token = self.token_service.generate_temp_2fa_token(&user.id)?;
            return Ok((
                OAuthExchangeResponseDto {
                    user: None,
                    access_token: None,
                    refresh_token: None,
                    requires_2fa: true,
                    temp_token: Some(temp_token),
                    linked_identity: None,
                },
                user.id,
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

        let user_id = user.id.clone();
        let user_dto: UserResponseDto = user.into();
        Ok((
            OAuthExchangeResponseDto {
                user: Some(user_dto),
                access_token: Some(access_token),
                refresh_token: Some(refresh_token),
                requires_2fa: false,
                temp_token: None,
                linked_identity: None,
            },
            user_id,
        ))
    }

    /// Redeems a one-use handoff code for the encrypted exchange payload, which
    /// contains either tokens or a 2FA challenge.
    ///
    /// # Arguments
    /// * `code` - Handoff code previously redirected to the BFF.
    ///
    /// # Returns
    /// The decrypted exchange response.
    ///
    /// # Errors
    /// Returns unauthorized for missing, unknown, expired, or already-used
    /// codes, and internal errors if the stored payload cannot be decrypted or
    /// parsed.
    pub async fn exchange(&self, code: &str) -> Result<OAuthExchangeResponseDto> {
        if code.trim().is_empty() {
            return Err(AppError::Unauthorized("Exchange code is missing".into()));
        }
        let handoff = self
            .handoff_repo
            .consume_by_hash(&hash_handoff_code(code.trim()))
            .await?
            .ok_or_else(|| {
                AppError::Unauthorized("Exchange code is invalid, expired, or already used".into())
            })?;
        let payload = self.crypto.decrypt(&handoff.encrypted_payload)?;
        serde_json::from_str(&payload)
            .map_err(|_| AppError::Internal("Stored auth handoff payload is invalid".into()))
    }

    /// Lists the provider links owned by a user.
    ///
    /// # Arguments
    /// * `user_id` - User whose links are requested.
    ///
    /// # Returns
    /// The user's linked identities as DTOs.
    ///
    /// # Errors
    /// Propagates repository failures.
    pub async fn list_identities(&self, user_id: &UserId) -> Result<Vec<OAuthIdentityDto>> {
        Ok(self
            .identity_repo
            .list_for_user(user_id)
            .await?
            .into_iter()
            .map(OAuthIdentityDto::from)
            .collect())
    }

    /// Removes a provider link, refusing when it is the user's last usable
    /// sign-in method (no password and no other link).
    ///
    /// # Arguments
    /// * `user_id` - Authenticated owner of the link.
    /// * `identity_id` - Link to remove.
    ///
    /// # Returns
    /// Nothing on success; the link is deleted.
    ///
    /// # Errors
    /// Returns not-found when the link is missing or owned by another user,
    /// conflict for the last sign-in method, and repository failures.
    pub async fn unlink_identity(&self, user_id: &UserId, identity_id: &str) -> Result<()> {
        let identity = self
            .identity_repo
            .find_by_id(identity_id)
            .await?
            .ok_or_else(|| AppError::NotFound("Linked identity not found".into()))?;
        if identity.user_id != *user_id {
            return Err(AppError::NotFound("Linked identity not found".into()));
        }

        let user = self
            .user_repo
            .find_by_id(user_id)
            .await?
            .ok_or_else(|| AppError::NotFound("User not found".into()))?;
        let has_password = !user.password_hash.trim().is_empty()
            && user.password_hash != OAUTH_ONLY_PASSWORD_MARKER;

        let linked_count = self.identity_repo.count_for_user(user_id).await?;
        if !has_password && linked_count <= 1 {
            return Err(AppError::Conflict(
                "Cannot remove the last usable sign-in method".into(),
            ));
        }

        if !self.identity_repo.delete(&identity.id).await? {
            return Err(AppError::NotFound("Linked identity not found".into()));
        }
        Ok(())
    }

    /// Lists every provider configuration in admin form, including disabled
    /// ones and secret-presence flags (never the secret itself).
    ///
    /// # Returns
    /// Admin DTOs for all configured providers.
    ///
    /// # Errors
    /// Propagates repository failures.
    pub async fn list_admin_providers(&self) -> Result<Vec<OAuthProviderAdminDto>> {
        Ok(self
            .provider_repo
            .list_all()
            .await?
            .into_iter()
            .map(admin_dto)
            .collect())
    }

    /// Creates or partially updates a provider configuration. Omitted optional
    /// fields keep their stored values, empty strings clear optional fields,
    /// and defaults are inferred from the provider type where possible.
    ///
    /// # Arguments
    /// * `provider_key` - Path key, normalized and validated.
    /// * `request` - Sparse update fields; unset entries preserve stored data.
    ///
    /// # Returns
    /// The persisted provider in admin form.
    ///
    /// # Errors
    /// Returns validation errors for bad keys, missing required fields, or
    /// invalid redirect URLs, plus crypto, endpoint-validation, and repository
    /// failures.
    pub async fn upsert_admin_provider(
        &self,
        provider_key: &str,
        request: OAuthProviderUpsertRequestDto,
    ) -> Result<OAuthProviderAdminDto> {
        let provider_key = normalize_provider_key(provider_key)?;
        let existing = self.provider_repo.find_by_key(&provider_key).await?;

        let provider_type = request
            .provider_type
            .or_else(|| existing.as_ref().map(|provider| provider.provider_type))
            .unwrap_or_else(|| infer_provider_type(&provider_key));

        let client_id = request
            .client_id
            .as_deref()
            .map(str::trim)
            .filter(|value| !value.is_empty())
            .map(str::to_string)
            .or_else(|| existing.as_ref().map(|provider| provider.client_id.clone()))
            .ok_or_else(|| AppError::Validation("client_id is required".into()))?;

        let encrypted_client_secret = match request.client_secret.as_deref() {
            Some(secret) if !secret.trim().is_empty() => self.crypto.encrypt(secret.trim())?,
            _ => existing
                .as_ref()
                .map(|provider| provider.encrypted_client_secret.clone())
                .ok_or_else(|| AppError::Validation("client_secret is required".into()))?,
        };

        let redirect_uri = request
            .redirect_uri
            .as_deref()
            .map(str::trim)
            .filter(|value| !value.is_empty())
            .map(str::to_string)
            .or_else(|| {
                existing
                    .as_ref()
                    .map(|provider| provider.redirect_uri.clone())
            })
            .ok_or_else(|| AppError::Validation("redirect_uri is required".into()))?;
        validate_redirect_uri(&redirect_uri)?;

        let issuer = merge_optional(
            existing
                .as_ref()
                .and_then(|provider| provider.issuer.clone()),
            request.issuer,
        )
        .or_else(|| provider_type.default_issuer().map(str::to_string));

        let scopes = match request.scopes {
            Some(scopes) if !scopes.is_empty() => scopes,
            Some(_) => provider_type.default_scopes(),
            None => existing
                .as_ref()
                .map(|provider| provider.scopes.clone())
                .filter(|scopes| !scopes.is_empty())
                .unwrap_or_else(|| provider_type.default_scopes()),
        };

        let now = Utc::now();
        let provider = OAuthProviderConfig {
            provider_key: provider_key.clone(),
            name: optional_trimmed(request.name)
                .or_else(|| existing.as_ref().map(|provider| provider.name.clone()))
                .unwrap_or_else(|| provider_key.clone()),
            provider_type,
            issuer,
            client_id,
            encrypted_client_secret,
            redirect_uri,
            scopes,
            authorization_endpoint: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.authorization_endpoint.clone()),
                request.authorization_endpoint,
            ),
            token_endpoint: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.token_endpoint.clone()),
                request.token_endpoint,
            ),
            userinfo_endpoint: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.userinfo_endpoint.clone()),
                request.userinfo_endpoint,
            ),
            email_endpoint: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.email_endpoint.clone()),
                request.email_endpoint,
            ),
            jwks_uri: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.jwks_uri.clone()),
                request.jwks_uri,
            ),
            subject_claim: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.subject_claim.clone()),
                request.subject_claim,
            ),
            email_claim: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.email_claim.clone()),
                request.email_claim,
            ),
            name_claim: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.name_claim.clone()),
                request.name_claim,
            ),
            email_verified_claim: merge_optional(
                existing
                    .as_ref()
                    .and_then(|provider| provider.email_verified_claim.clone()),
                request.email_verified_claim,
            ),
            is_enabled: request
                .is_enabled
                .or_else(|| existing.as_ref().map(|provider| provider.is_enabled))
                .unwrap_or(true),
            created_at: existing
                .as_ref()
                .map(|provider| provider.created_at)
                .unwrap_or(now),
            updated_at: now,
        };

        self.validate_provider_config(&provider).await?;
        self.provider_repo.save(&provider).await?;
        Ok(admin_dto(provider))
    }

    /// Validates a provider configuration before persistence: required issuer
    /// for OIDC, required endpoints for manual OAuth2, SSRF-safe endpoint URLs,
    /// and resolvable metadata.
    ///
    /// # Arguments
    /// * `provider` - Candidate configuration to validate.
    ///
    /// # Returns
    /// `Ok(())` when the configuration is usable.
    ///
    /// # Errors
    /// Returns validation errors for missing prerequisites or unsafe endpoints,
    /// and external errors if discovery/resolution fails.
    async fn validate_provider_config(&self, provider: &OAuthProviderConfig) -> Result<()> {
        if provider.provider_type.is_oidc() && provider.issuer.as_deref().is_none() {
            return Err(AppError::Validation(
                "OIDC providers require an issuer".into(),
            ));
        }
        if !provider.provider_type.is_oidc() {
            if provider.authorization_endpoint.is_none()
                && provider
                    .provider_type
                    .default_authorization_endpoint()
                    .is_none()
            {
                return Err(AppError::Validation(
                    "authorization_endpoint is required".into(),
                ));
            }
            if provider.token_endpoint.is_none()
                && provider.provider_type.default_token_endpoint().is_none()
            {
                return Err(AppError::Validation("token_endpoint is required".into()));
            }
            if provider.userinfo_endpoint.is_none()
                && provider.provider_type.default_userinfo_endpoint().is_none()
            {
                return Err(AppError::Validation("userinfo_endpoint is required".into()));
            }
        }

        for endpoint in [
            provider.issuer.as_deref(),
            provider.authorization_endpoint.as_deref(),
            provider.token_endpoint.as_deref(),
            provider.userinfo_endpoint.as_deref(),
            provider.email_endpoint.as_deref(),
            provider.jwks_uri.as_deref(),
        ]
        .into_iter()
        .flatten()
        {
            self.provider_client.validate_endpoint(endpoint).await?;
        }

        // Resolve (and for OIDC, discover) once so unsafe discovered endpoints
        // are rejected at configuration time as well as at use time.
        self.provider_client.resolve_endpoints(provider).await?;
        Ok(())
    }

    /// Deletes a configured provider by key.
    ///
    /// # Arguments
    /// * `provider_key` - Key to delete, normalized before use.
    ///
    /// # Returns
    /// Nothing on success.
    ///
    /// # Errors
    /// Returns validation for a malformed key, not-found when no provider
    /// matches, and repository failures.
    pub async fn delete_admin_provider(&self, provider_key: &str) -> Result<()> {
        let provider_key = normalize_provider_key(provider_key)?;
        if !self.provider_repo.delete(&provider_key).await? {
            return Err(AppError::NotFound("OAuth provider not found".into()));
        }
        Ok(())
    }

    /// Loads a provider by key and requires that it is currently enabled.
    ///
    /// # Arguments
    /// * `provider_key` - Provider key to normalize and look up.
    ///
    /// # Returns
    /// The enabled provider configuration.
    ///
    /// # Errors
    /// Returns validation for a malformed key, not-found for missing or
    /// disabled providers, and repository failures.
    async fn require_enabled_provider(&self, provider_key: &str) -> Result<OAuthProviderConfig> {
        let provider_key = normalize_provider_key(provider_key)?;
        match self.provider_repo.find_by_key(&provider_key).await? {
            Some(provider) if provider.is_enabled => Ok(provider),
            _ => Err(AppError::NotFound("OAuth provider not found".into())),
        }
    }

    /// Parses and validates the configured web BFF callback URL.
    ///
    /// # Returns
    /// A parsed http(s) URL with a host and no embedded credentials.
    ///
    /// # Errors
    /// Returns service-unavailable when the URL is missing, unparseable, or
    /// violates the scheme/host/credential rules.
    fn web_callback_url(&self) -> Result<reqwest::Url> {
        let raw = self
            .web_callback_url
            .as_deref()
            .filter(|url| !url.trim().is_empty())
            .ok_or_else(|| {
                AppError::ServiceUnavailable("OAUTH_WEB_CALLBACK_URL is not configured".into())
            })?;
        let url = reqwest::Url::parse(raw).map_err(|_| {
            AppError::ServiceUnavailable("OAUTH_WEB_CALLBACK_URL is invalid".into())
        })?;
        if !matches!(url.scheme(), "http" | "https")
            || url.host_str().is_none()
            || !url.username().is_empty()
            || url.password().is_some()
        {
            return Err(AppError::ServiceUnavailable(
                "OAUTH_WEB_CALLBACK_URL is invalid".into(),
            ));
        }
        Ok(url)
    }

    /// Builds a browser redirect to the web BFF carrying a stable error code.
    ///
    /// # Arguments
    /// * `code` - Error code to surface.
    ///
    /// # Returns
    /// A redirect whose location is the BFF URL plus `?error=...`.
    ///
    /// # Errors
    /// Returns service-unavailable when the callback URL is not configured or
    /// invalid.
    fn error_redirect(&self, code: CallbackErrorCode) -> Result<CallbackRedirect> {
        let mut url = self.web_callback_url()?;
        url.query_pairs_mut().append_pair("error", code.as_str());
        Ok(CallbackRedirect {
            location: url.to_string(),
        })
    }
}

/// Maps a provider config to its admin DTO, reporting secret presence instead
/// of exposing the encrypted secret.
///
/// # Arguments
/// * `provider` - Provider configuration to expose.
///
/// # Returns
/// The admin-facing representation.
fn admin_dto(provider: OAuthProviderConfig) -> OAuthProviderAdminDto {
    OAuthProviderAdminDto {
        provider_key: provider.provider_key,
        name: provider.name,
        provider_type: provider.provider_type,
        issuer: provider.issuer,
        client_id: provider.client_id,
        has_client_secret: !provider.encrypted_client_secret.is_empty(),
        redirect_uri: provider.redirect_uri,
        scopes: provider.scopes,
        authorization_endpoint: provider.authorization_endpoint,
        token_endpoint: provider.token_endpoint,
        userinfo_endpoint: provider.userinfo_endpoint,
        email_endpoint: provider.email_endpoint,
        jwks_uri: provider.jwks_uri,
        subject_claim: provider.subject_claim,
        email_claim: provider.email_claim,
        name_claim: provider.name_claim,
        email_verified_claim: provider.email_verified_claim,
        is_enabled: provider.is_enabled,
        created_at: provider.created_at,
        updated_at: provider.updated_at,
    }
}

/// Merges an optional update into an optional stored value: `None` preserves
/// the old value, an empty/whitespace string clears it, and anything else
/// replaces it trimmed.
///
/// # Arguments
/// * `existing` - Currently stored value.
/// * `update` - Incoming update value.
///
/// # Returns
/// The merged optional value.
fn merge_optional(existing: Option<String>, update: Option<String>) -> Option<String> {
    match update {
        None => existing,
        Some(value) if value.trim().is_empty() => None,
        Some(value) => Some(value.trim().to_string()),
    }
}

/// Normalizes and validates a provider key: trimmed lowercase, 2-64 characters
/// of ASCII alphanumerics, underscore, or hyphen.
///
/// # Arguments
/// * `raw` - Raw path key from the API.
///
/// # Returns
/// The normalized key.
///
/// # Errors
/// Returns [`AppError::Validation`] when the key violates the charset or length
/// rules.
fn normalize_provider_key(raw: &str) -> Result<String> {
    let key = raw.trim().to_ascii_lowercase();
    if key.len() < 2
        || key.len() > 64
        || !key
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_' || byte == b'-')
    {
        return Err(AppError::Validation(
            "provider_key must be 2-64 lowercase letters, digits, '_' or '-'".into(),
        ));
    }
    Ok(key)
}

/// Infers a provider type from a well-known key, defaulting to generic OAuth2.
///
/// # Arguments
/// * `provider_key` - Normalized provider key.
///
/// # Returns
/// The matching built-in provider type or [`OAuthProviderType::OAuth2`].
fn infer_provider_type(provider_key: &str) -> OAuthProviderType {
    match provider_key {
        "google" => OAuthProviderType::Google,
        "github" => OAuthProviderType::Github,
        "facebook" => OAuthProviderType::Facebook,
        _ => OAuthProviderType::OAuth2,
    }
}

/// Compares two strings for equality in constant time to avoid leaking state
/// token contents through timing.
///
/// # Arguments
/// * `left` - First string (e.g. cookie value).
/// * `right` - Second string (e.g. state token).
///
/// # Returns
/// `true` only when lengths match and bytes are equal.
fn constant_time_eq(left: &str, right: &str) -> bool {
    left.len() == right.len() && left.as_bytes().ct_eq(right.as_bytes()).into()
}

/// Maps an application error raised during callback completion to a stable
/// browser-facing error code, or `None` when the error is infrastructure-level
/// and should surface as a server error instead.
///
/// # Arguments
/// * `error` - Error from the callback completion path.
///
/// # Returns
/// The redirect error code, or `None` for internal/database failures.
fn callback_error_code(error: &AppError) -> Option<CallbackErrorCode> {
    match error {
        AppError::Unauthorized(_) => Some(CallbackErrorCode::OAuthFailed),
        AppError::Forbidden(_) => Some(CallbackErrorCode::EmailUnverified),
        AppError::Conflict(_) => Some(CallbackErrorCode::AccountExists),
        AppError::Validation(_) | AppError::ExternalService(_) => {
            Some(CallbackErrorCode::OAuthFailed)
        }
        AppError::NotFound(_) => Some(CallbackErrorCode::OAuthFailed),
        AppError::Database(_) | AppError::Internal(_) | AppError::ServiceUnavailable(_) => None,
    }
}
