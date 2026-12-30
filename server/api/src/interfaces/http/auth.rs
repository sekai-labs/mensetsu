use std::net::{IpAddr, SocketAddr};

use axum::{
    extract::{ConnectInfo, State},
    http::{header, HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};

use crate::{
    contexts::identity::application::dtos::{
        AuthResponseDto, Login2faRequestDto, LoginRequestDto, LoginResponseDto, MessageResponseDto,
        RefreshTokenRequestDto, RegisterRequestDto, TokenResponseDto, TotpSetupResponseDto,
        UserResponseDto, VerifyTotpRequestDto,
    },
    interfaces::http::{extractors::authenticated_user::AuthenticatedUser, workspaces::AppState},
    shared::error::{AppError, Result},
};

/// Returns true when the peer is a local or private-network proxy hop.
fn is_trusted_proxy(peer: IpAddr) -> bool {
    match peer {
        IpAddr::V4(ip) => ip.is_loopback() || ip.is_private() || ip.is_link_local(),
        IpAddr::V6(ip) => {
            let first = ip.segments()[0];
            ip.is_loopback() || (first & 0xfe00) == 0xfc00 || (first & 0xffc0) == 0xfe80
        }
    }
}

fn parse_forwarded_ip(raw: &str) -> Option<IpAddr> {
    let trimmed = raw.trim().trim_matches('"');
    trimmed.parse::<IpAddr>().ok()
}

/// Extracts the client IP, trusting proxy headers only from local/private hops.
///
/// When the TCP peer is a trusted proxy hop, the last valid `X-Forwarded-For`
/// entry (appended by the nearest proxy) is used, falling back to `X-Real-IP`.
/// Direct non-proxy peers are always recorded by their socket address.
pub(crate) fn client_ip(headers: &HeaderMap, peer: SocketAddr) -> Option<String> {
    let peer_ip = peer.ip();
    if !is_trusted_proxy(peer_ip) {
        return Some(peer_ip.to_string());
    }
    let forwarded = headers
        .get("x-forwarded-for")
        .and_then(|value| value.to_str().ok())
        .and_then(|value| value.rsplit(',').find_map(parse_forwarded_ip));
    let real_ip = headers
        .get("x-real-ip")
        .and_then(|value| value.to_str().ok())
        .and_then(parse_forwarded_ip);
    Some(forwarded.or(real_ip).unwrap_or(peer_ip).to_string())
}

/// Builds the router for registration, login, 2FA, token refresh, logout, and profile endpoints.
///
/// # Arguments
/// * `state` - Application state shared with all auth handlers.
///
/// # Returns
/// A router mounting the `/api/v1/auth/*` routes.
pub fn auth_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/auth/register", post(register))
        .route("/api/v1/auth/login", post(login))
        .route("/api/v1/auth/login-2fa", post(login_2fa))
        .route("/api/v1/auth/2fa/setup", post(setup_2fa))
        .route("/api/v1/auth/2fa/verify", post(verify_2fa))
        .route("/api/v1/auth/2fa/disable", post(disable_2fa))
        .route("/api/v1/auth/refresh", post(refresh))
        .route("/api/v1/auth/logout", post(logout))
        .route("/api/v1/auth/logout-all", post(logout_all))
        .route("/api/v1/auth/me", get(me))
        .with_state(state)
}

/// Reads the refresh token from the `mensetsu_refresh` cookie, if present.
///
/// # Arguments
/// * `headers` - Request headers that may contain a `Cookie` header.
///
/// # Returns
/// The trimmed cookie value, or `None` when the header or cookie is missing/unreadable.
fn extract_refresh_token_from_cookies(headers: &HeaderMap) -> Option<String> {
    if let Some(cookie_header) = headers.get(header::COOKIE) {
        if let Ok(cookie_str) = cookie_header.to_str() {
            for cookie in cookie_str.split(';') {
                let parts: Vec<&str> = cookie.trim().splitn(2, '=').collect();
                if parts.len() == 2 && parts[0] == "mensetsu_refresh" {
                    return Some(parts[1].trim().to_string());
                }
            }
        }
    }
    None
}

/// Builds `Set-Cookie` values for the access and refresh tokens.
///
/// Both cookies are `HttpOnly`, `Secure`, `SameSite=Lax`, and scoped to `/`; their `Max-Age` comes
/// from the configured token TTLs in seconds.
///
/// # Arguments
/// * `access_token` - Short-lived access token to place in `mensetsu_access`.
/// * `refresh_token` - Long-lived refresh token to place in `mensetsu_refresh`.
/// * `access_ttl` - Access-cookie lifetime in seconds.
/// * `refresh_ttl` - Refresh-cookie lifetime in seconds.
///
/// # Returns
/// Two cookie header strings, access token first.
fn build_auth_cookies(
    access_token: &str,
    refresh_token: &str,
    access_ttl: i64,
    refresh_ttl: i64,
) -> Vec<String> {
    vec![
        format!(
            "mensetsu_access={access_token}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age={access_ttl}"
        ),
        format!(
            "mensetsu_refresh={refresh_token}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age={refresh_ttl}"
        ),
    ]
}

/// Builds expired `Set-Cookie` values that remove the access and refresh cookies on logout.
///
/// # Returns
/// Two cookie header strings with `Max-Age=0` and a 1970 expiry, clearing both auth cookies.
fn build_clear_cookies() -> Vec<String> {
    vec![
        "mensetsu_access=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT".to_string(),
        "mensetsu_refresh=; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT".to_string(),
    ]
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/register",
    security(()),
    request_body = RegisterRequestDto,
    responses(
        (status = 201, description = "Registration successful", body = AuthResponseDto),
        (status = 400, description = "Validation error"),
        (status = 409, description = "Email already registered")
    )
)]
/// Registers a new account and starts an authenticated session.
///
/// Captures the user agent and client IP for the session audit trail, delegates registration to the
/// identity service, and sets auth cookies on the `201 Created` response.
///
/// # Arguments
/// * `state` - Application state providing the identity service and cookie TTL configuration.
/// * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
/// * `payload` - Registration details to validate and persist.
///
/// # Returns
/// A `201 Created` JSON auth response with access/refresh cookies attached.
///
/// # Errors
/// Propagates registration failures such as validation errors or an already-registered email.
pub async fn register(
    State(state): State<AppState>,
    ConnectInfo(peer_addr): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(payload): Json<RegisterRequestDto>,
) -> Result<Response> {
    let user_agent = headers
        .get(header::USER_AGENT)
        .and_then(|h| h.to_str().ok())
        .map(String::from);
    let ip_address = client_ip(&headers, peer_addr);

    let auth_data = state
        .identity_service
        .register(payload, user_agent, ip_address)
        .await?;

    let cookies = build_auth_cookies(
        &auth_data.access_token,
        &auth_data.refresh_token,
        state.config.access_token_ttl_seconds,
        state.config.refresh_token_ttl_seconds,
    );

    let mut response = (StatusCode::CREATED, Json(auth_data)).into_response();
    for cookie in cookies {
        if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
            response.headers_mut().append(header::SET_COOKIE, hv);
        }
    }

    Ok(response)
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/login",
    security(()),
    request_body = LoginRequestDto,
    responses(
        (status = 200, description = "Login response or 2FA challenge", body = LoginResponseDto),
        (status = 401, description = "Invalid credentials or account suspended")
    )
)]
/// Authenticates with email and password, optionally returning a 2FA challenge.
///
/// When the identity service reports `requires_2fa`, the response contains the challenge and no
/// cookies; otherwise auth cookies are attached to the `200 OK` response.
///
/// # Arguments
/// * `state` - Application state providing the identity service and cookie TTL configuration.
/// * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
/// * `payload` - Login credentials.
///
/// # Returns
/// A `200 OK` login response, with cookies only when authentication completed without 2FA.
///
/// # Errors
/// Propagates authentication failures such as invalid credentials or a suspended account.
pub async fn login(
    State(state): State<AppState>,
    ConnectInfo(peer_addr): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(payload): Json<LoginRequestDto>,
) -> Result<Response> {
    let user_agent = headers
        .get(header::USER_AGENT)
        .and_then(|h| h.to_str().ok())
        .map(String::from);
    let ip_address = client_ip(&headers, peer_addr);

    let login_data = state
        .identity_service
        .login(payload, user_agent, ip_address)
        .await?;

    if login_data.requires_2fa {
        return Ok((StatusCode::OK, Json(login_data)).into_response());
    }

    let mut response = (StatusCode::OK, Json(&login_data)).into_response();
    if let (Some(access), Some(refresh)) = (&login_data.access_token, &login_data.refresh_token) {
        let cookies = build_auth_cookies(
            access,
            refresh,
            state.config.access_token_ttl_seconds,
            state.config.refresh_token_ttl_seconds,
        );
        for cookie in cookies {
            if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
                response.headers_mut().append(header::SET_COOKIE, hv);
            }
        }
    }

    Ok(response)
}
#[utoipa::path(
    post,
    path = "/api/v1/auth/login-2fa",
    security(()),
    request_body = Login2faRequestDto,
    responses(
        (status = 200, description = "Authenticated with 2FA", body = AuthResponseDto),
        (status = 401, description = "Invalid or expired 2FA code")
    )
)]
/// Completes login by validating a TOTP code for a user that required 2FA.
///
/// On success issues access/refresh cookies just like a normal login.
///
/// # Arguments
/// * `state` - Application state providing the identity service and cookie TTL configuration.
/// * `headers` - Request headers used to capture `User-Agent` and forwarded IP.
/// * `payload` - Challenge token and TOTP code.
///
/// # Returns
/// A `200 OK` auth response with auth cookies attached.
///
/// # Errors
/// Propagates invalid/expired 2FA code or session errors.
pub async fn login_2fa(
    State(state): State<AppState>,
    ConnectInfo(peer_addr): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Json(payload): Json<crate::contexts::identity::application::dtos::Login2faRequestDto>,
) -> Result<Response> {
    let user_agent = headers
        .get(header::USER_AGENT)
        .and_then(|h| h.to_str().ok())
        .map(String::from);
    let ip_address = client_ip(&headers, peer_addr);

    let auth_data = state
        .identity_service
        .login_2fa(payload, user_agent, ip_address)
        .await?;

    let cookies = build_auth_cookies(
        &auth_data.access_token,
        &auth_data.refresh_token,
        state.config.access_token_ttl_seconds,
        state.config.refresh_token_ttl_seconds,
    );

    let mut response = (StatusCode::OK, Json(auth_data)).into_response();
    for cookie in cookies {
        if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
            response.headers_mut().append(header::SET_COOKIE, hv);
        }
    }

    Ok(response)
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/2fa/setup",
    responses(
        (status = 200, description = "Initiate 2FA setup and get QR code", body = TotpSetupResponseDto),
        (status = 401, description = "Unauthorized")
    )
)]
/// Begins TOTP enrollment for the authenticated user, returning the secret and provisioning URI.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - Authenticated user enrolling in 2FA.
///
/// # Returns
/// JSON with the TOTP setup data (including the QR/provisioning information).
///
/// # Errors
/// Propagates identity-service errors, such as the user not being found.
pub async fn setup_2fa(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<crate::contexts::identity::application::dtos::TotpSetupResponseDto>> {
    let setup = state
        .identity_service
        .setup_totp(&auth_user.user_id)
        .await?;
    Ok(Json(setup))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/2fa/verify",
    request_body = VerifyTotpRequestDto,
    responses(
        (status = 200, description = "Verify code and activate 2FA", body = UserResponseDto),
        (status = 401, description = "Invalid code")
    )
)]
/// Verifies a TOTP code and activates 2FA for the authenticated user.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - Authenticated user completing enrollment.
/// * `payload` - TOTP code to validate.
///
/// # Returns
/// JSON of the updated user with 2FA enabled.
///
/// # Errors
/// Propagates an invalid-code error or identity-service failures.
pub async fn verify_2fa(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Json(payload): Json<crate::contexts::identity::application::dtos::VerifyTotpRequestDto>,
) -> Result<Json<crate::contexts::identity::application::dtos::UserResponseDto>> {
    let user = state
        .identity_service
        .verify_and_enable_totp(&auth_user.user_id, &payload.code)
        .await?;
    Ok(Json(user))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/2fa/disable",
    request_body = VerifyTotpRequestDto,
    responses(
        (status = 200, description = "Disable 2FA", body = UserResponseDto),
        (status = 401, description = "Invalid code")
    )
)]
/// Verifies the current TOTP code and disables 2FA for the authenticated user.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - Authenticated user disabling 2FA.
/// * `payload` - TOTP code proving possession of the second factor.
///
/// # Returns
/// JSON of the updated user with 2FA disabled.
///
/// # Errors
/// Propagates an invalid-code error or identity-service failures.
pub async fn disable_2fa(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Json(payload): Json<crate::contexts::identity::application::dtos::VerifyTotpRequestDto>,
) -> Result<Json<crate::contexts::identity::application::dtos::UserResponseDto>> {
    let user = state
        .identity_service
        .disable_totp(&auth_user.user_id, &payload.code)
        .await?;
    Ok(Json(user))
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/refresh",
    security(()),
    request_body(content = Option<RefreshTokenRequestDto>),
    responses(
        (status = 200, description = "Token refreshed", body = TokenResponseDto),
        (status = 401, description = "Invalid or expired refresh token")
    )
)]
/// Rotates tokens using a refresh token from the JSON body or the refresh cookie.
///
/// # Arguments
/// * `state` - Application state providing the identity service and cookie TTL configuration.
/// * `headers` - Request headers that may carry the refresh cookie.
/// * `body` - Optional JSON body carrying an explicit refresh token; takes precedence over cookie.
///
/// # Returns
/// A `200 OK` token response with the rotated access/refresh cookies set.
///
/// # Errors
/// Returns `Unauthorized` when no refresh token is supplied, and propagates invalid or expired
/// token errors from the identity service.
pub async fn refresh(
    State(state): State<AppState>,
    headers: HeaderMap,
    body: Option<Json<RefreshTokenRequestDto>>,
) -> Result<Response> {
    let raw_refresh_token = body
        .and_then(|Json(b)| b.refresh_token)
        .or_else(|| extract_refresh_token_from_cookies(&headers))
        .ok_or_else(|| AppError::Unauthorized("Refresh token missing".into()))?;

    let token_data = state.identity_service.refresh(&raw_refresh_token).await?;

    let cookies = build_auth_cookies(
        &token_data.access_token,
        &token_data.refresh_token,
        state.config.access_token_ttl_seconds,
        state.config.refresh_token_ttl_seconds,
    );

    let mut response = (StatusCode::OK, Json(token_data)).into_response();
    for cookie in cookies {
        if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
            response.headers_mut().append(header::SET_COOKIE, hv);
        }
    }

    Ok(response)
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/logout",
    responses(
        (status = 200, description = "Logged out successfully", body = MessageResponseDto)
    )
)]
/// Ends the caller's current session and clears auth cookies.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - Authenticated user/session to log out.
///
/// # Returns
/// A `200 OK` message response with both auth cookies expired.
///
/// # Errors
/// Propagates identity-service errors when the session cannot be invalidated.
pub async fn logout(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Response> {
    state.identity_service.logout(&auth_user.session_id).await?;

    let mut response = (
        StatusCode::OK,
        Json(MessageResponseDto {
            message: "Logged out successfully".into(),
        }),
    )
        .into_response();

    for cookie in build_clear_cookies() {
        if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
            response.headers_mut().append(header::SET_COOKIE, hv);
        }
    }

    Ok(response)
}

#[utoipa::path(
    post,
    path = "/api/v1/auth/logout-all",
    responses(
        (status = 200, description = "Logged out from all sessions", body = MessageResponseDto)
    )
)]
/// Revokes every session belonging to the authenticated user and clears auth cookies.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - User whose sessions should all be invalidated.
///
/// # Returns
/// A `200 OK` message response with both auth cookies expired.
///
/// # Errors
/// Propagates identity-service errors when sessions cannot be revoked.
pub async fn logout_all(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Response> {
    state
        .identity_service
        .logout_all(&auth_user.user_id)
        .await?;

    let mut response = (
        StatusCode::OK,
        Json(MessageResponseDto {
            message: "Logged out from all sessions successfully".into(),
        }),
    )
        .into_response();

    for cookie in build_clear_cookies() {
        if let Ok(hv) = header::HeaderValue::from_str(&cookie) {
            response.headers_mut().append(header::SET_COOKIE, hv);
        }
    }

    Ok(response)
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/me",
    responses(
        (status = 200, description = "Current authenticated user profile", body = UserResponseDto),
        (status = 401, description = "Unauthorized")
    )
)]
/// Returns the authenticated user's profile wrapped in a `user` object.
///
/// # Arguments
/// * `state` - Application state providing the identity service.
/// * `auth_user` - Authenticated user whose profile is requested.
///
/// # Returns
/// JSON of the form `{"user": {...}}` containing the current profile.
///
/// # Errors
/// Propagates identity-service lookup errors, including user-not-found.
pub async fn me(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<serde_json::Value>> {
    let user = state
        .identity_service
        .get_user_by_id(&auth_user.user_id)
        .await?;

    Ok(Json(serde_json::json!({
        "user": user
    })))
}
