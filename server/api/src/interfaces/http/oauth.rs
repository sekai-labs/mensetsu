use std::net::SocketAddr;

use axum::{
    extract::{ConnectInfo, Path, Query, State},
    http::{header, HeaderMap, HeaderValue, StatusCode},
    response::{IntoResponse, Response},
    routing::{delete, get, post, put},
    Json, Router,
};

use crate::contexts::identity::application::oauth_dtos::{
    OAuthCallbackQuery, OAuthExchangeRequestDto, OAuthExchangeResponseDto, OAuthIdentityDto,
    OAuthLinkStartResponseDto, OAuthProviderAdminDto, OAuthProviderSummaryDto,
    OAuthProviderUpsertRequestDto,
};
use crate::interfaces::http::{
    admin::verify_admin, extractors::authenticated_user::AuthenticatedUser, workspaces::AppState,
};
use crate::shared::error::{AppError, Result};

const OAUTH_STATE_COOKIE: &str = "mensetsu_oauth_state";
const OAUTH_STATE_COOKIE_PATH: &str = "/api/v1/auth/oauth";

/// Builds the OAuth router for provider discovery, login/link flows, callbacks,
/// handoff exchange, account management, and admin provider configuration.
///
/// # Arguments
/// * `state` - Application state shared by the handlers.
///
/// # Returns
/// A [`Router`] with the OAuth and admin OAuth routes attached and state applied.
pub fn oauth_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/auth/oauth/providers", get(list_providers))
        .route(
            "/api/v1/auth/oauth/authorize/{provider_key}",
            get(authorize_login),
        )
        .route(
            "/api/v1/auth/oauth/link/{provider_key}",
            post(authorize_link),
        )
        .route("/api/v1/auth/oauth/callback", get(oauth_callback))
        .route("/api/v1/auth/oauth/exchange", post(exchange_handoff))
        .route("/api/v1/auth/oauth/accounts", get(list_accounts))
        .route(
            "/api/v1/auth/oauth/accounts/{identity_id}",
            delete(unlink_account),
        )
        .route("/api/v1/admin/oauth/providers", get(admin_list_providers))
        .route(
            "/api/v1/admin/oauth/providers/{provider_key}",
            put(admin_upsert_provider).delete(admin_delete_provider),
        )
        .with_state(state)
}

/// Returns the configured OAuth service or a service-unavailable error.
///
/// OAuth is optional, so handlers fail uniformly when it is not configured.
///
/// # Arguments
/// * `state` - Application state that may hold the OAuth service.
///
/// # Returns
/// A shared reference to the configured `OAuthService`.
///
/// # Errors
/// Returns [`AppError::ServiceUnavailable`] when OAuth is not configured.
fn oauth_service(
    state: &AppState,
) -> Result<&std::sync::Arc<crate::contexts::identity::application::oauth_service::OAuthService>> {
    state
        .oauth_service
        .as_ref()
        .ok_or_else(|| AppError::ServiceUnavailable("OAuth is not configured".into()))
}

/// Extracts the OAuth state value from the request's cookie header.
///
/// # Arguments
/// * `headers` - Incoming request headers.
///
/// # Returns
/// The state cookie value, or `None` when the header is absent, malformed, or lacks
/// the OAuth state cookie.
fn state_cookie(headers: &HeaderMap) -> Option<String> {
    let cookie_header = headers.get(header::COOKIE)?.to_str().ok()?;
    for cookie in cookie_header.split(';') {
        if let Some((name, value)) = cookie.trim().split_once('=') {
            if name == OAUTH_STATE_COOKIE {
                return Some(value.trim().to_string());
            }
        }
    }
    None
}

/// Serialises the CSRF state cookie set when starting a login flow.
///
/// The cookie is `HttpOnly`, `Secure`, `SameSite=Lax`, scoped to the OAuth path, and
/// expires after the supplied TTL.
///
/// # Arguments
/// * `state` - Opaque state value to round-trip.
/// * `ttl_seconds` - Cookie lifetime in seconds.
///
/// # Returns
/// A `Set-Cookie` header value.
fn build_state_cookie(state: &str, ttl_seconds: i64) -> String {
    format!(
        "{OAUTH_STATE_COOKIE}={state}; HttpOnly; Secure; SameSite=Lax; Path={OAUTH_STATE_COOKIE_PATH}; Max-Age={ttl_seconds}"
    )
}

/// Serialises a cookie that immediately expires the OAuth state cookie.
///
/// # Returns
/// A `Set-Cookie` header value with `Max-Age=0` and a past expiry.
fn clear_state_cookie() -> String {
    format!(
        "{OAUTH_STATE_COOKIE}=; HttpOnly; Secure; SameSite=Lax; Path={OAUTH_STATE_COOKIE_PATH}; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT"
    )
}

/// Builds a 303 redirect response with optional `Set-Cookie` and no-store caching.
///
/// # Arguments
/// * `location` - Redirect target.
/// * `cookie` - Optional `Set-Cookie` value to append.
///
/// # Returns
/// The redirect [`Response`].
///
/// # Errors
/// Returns [`AppError::Internal`] when the location or cookie is not a valid header value.
fn redirect_response(location: &str, cookie: Option<String>) -> Result<Response> {
    let mut response = StatusCode::SEE_OTHER.into_response();
    response.headers_mut().insert(
        header::LOCATION,
        HeaderValue::from_str(location)
            .map_err(|_| AppError::Internal("Invalid OAuth redirect URL".into()))?,
    );
    response
        .headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    if let Some(cookie) = cookie {
        response.headers_mut().append(
            header::SET_COOKIE,
            HeaderValue::from_str(&cookie)
                .map_err(|_| AppError::Internal("Invalid OAuth cookie".into()))?,
        );
    }
    Ok(response)
}

/// Extracts caller-origin metadata used for audit and risk checks.
///
/// Uses the shared [`super::auth::client_ip`] helper, which trusts the last
/// `X-Forwarded-For` entry appended by the nearest proxy and falls back to
/// `X-Real-IP`.
///
/// # Arguments
/// * `headers` - Incoming request headers.
///
/// # Returns
/// A `(user_agent, ip_address)` tuple, each `None` when absent or non-UTF-8.
fn request_origin_headers(
    headers: &HeaderMap,
    peer_addr: SocketAddr,
) -> (Option<String>, Option<String>) {
    let user_agent = headers
        .get(header::USER_AGENT)
        .and_then(|value| value.to_str().ok())
        .map(str::to_string);
    let ip_address = super::auth::client_ip(headers, peer_addr);
    (user_agent, ip_address)
}

/// Lists publicly visible OAuth providers enabled for sign-in.
///
/// Unauthenticated. Returns 200 with enabled providers, or 503 when OAuth is not
/// configured (from [`oauth_service`]).
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
///
/// # Returns
/// Enabled provider summaries.
///
/// # Errors
/// Returns [`AppError::ServiceUnavailable`] when OAuth is unconfigured or propagates
/// service lookup failures.
#[utoipa::path(
    get,
    path = "/api/v1/auth/oauth/providers",
    security(()),
    responses(
        (status = 200, description = "Enabled OAuth providers", body = [OAuthProviderSummaryDto])
    )
)]
pub async fn list_providers(
    State(state): State<AppState>,
) -> Result<Json<Vec<OAuthProviderSummaryDto>>> {
    Ok(Json(oauth_service(&state)?.list_public_providers().await?))
}

/// Starts an OAuth login and redirects the browser to the identity provider.
///
/// Unauthenticated. Generates a CSRF state value and sets it in a short-lived secure
/// cookie before issuing a 303 redirect. An unknown or disabled provider yields 404.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `provider_key` - Provider key from the path.
///
/// # Returns
/// A 303 redirect response carrying the state cookie.
///
/// # Errors
/// Returns [`AppError`] for unknown providers, service failures, or invalid header values.
#[utoipa::path(
    get,
    path = "/api/v1/auth/oauth/authorize/{provider_key}",
    security(()),
    params(("provider_key" = String, Path, description = "OAuth provider key")),
    responses(
        (status = 303, description = "Redirect to the identity provider"),
        (status = 404, description = "Unknown or disabled provider")
    )
)]
pub async fn authorize_login(
    State(state): State<AppState>,
    Path(provider_key): Path<String>,
) -> Result<Response> {
    let start = oauth_service(&state)?.begin_login(&provider_key).await?;
    redirect_response(
        &start.authorization_url,
        Some(build_state_cookie(&start.state, start.expires_in_seconds)),
    )
}

/// Starts linking an additional OAuth identity to the authenticated account.
///
/// Requires authentication. Returns the provider authorization URL that the client
/// opens to complete linking; the account is bound via the state token.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller linking the identity.
/// * `provider_key` - Provider key from the path.
///
/// # Returns
/// The provider authorization URL.
///
/// # Errors
/// Returns [`AppError`] for unknown providers or service failures.
#[utoipa::path(
    post,
    path = "/api/v1/auth/oauth/link/{provider_key}",
    params(("provider_key" = String, Path, description = "OAuth provider key")),
    responses(
        (status = 200, description = "Provider authorization URL for explicit linking", body = OAuthLinkStartResponseDto),
        (status = 401, description = "Unauthorized")
    )
)]
pub async fn authorize_link(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(provider_key): Path<String>,
) -> Result<Json<OAuthLinkStartResponseDto>> {
    let start = oauth_service(&state)?
        .begin_link(&provider_key, &auth_user.user_id)
        .await?;
    Ok(Json(OAuthLinkStartResponseDto {
        authorization_url: start.authorization_url,
    }))
}

/// Handles the identity-provider redirect, completing login or account linking.
///
/// Unauthenticated. Validates the state against the cookie, exchanges the code upstream,
/// and redirects to the web BFF with a one-use exchange code or a stable error code. The
/// state cookie is always cleared. Invalid state yields 400.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `query` - Callback code/state/error parameters from the provider.
/// * `headers` - Request headers used for the state cookie, user agent, and client IP.
///
/// # Returns
/// A 303 redirect to the web BFF with the state cookie cleared.
///
/// # Errors
/// Returns [`AppError`] for invalid state, upstream exchange failures, or invalid header values.
#[utoipa::path(
    get,
    path = "/api/v1/auth/oauth/callback",
    security(()),
    params(OAuthCallbackQuery),
    responses(
        (status = 303, description = "Redirect to the web BFF with a one-use exchange code or stable error code"),
        (status = 400, description = "Invalid callback state")
    )
)]
pub async fn oauth_callback(
    State(state): State<AppState>,
    ConnectInfo(peer_addr): ConnectInfo<SocketAddr>,
    Query(query): Query<OAuthCallbackQuery>,
    headers: HeaderMap,
) -> Result<Response> {
    let (user_agent, ip_address) = request_origin_headers(&headers, peer_addr);
    let redirect = oauth_service(&state)?
        .handle_callback(
            query.code.as_deref(),
            query.state.as_deref(),
            query.error.as_deref(),
            state_cookie(&headers).as_deref(),
            user_agent,
            ip_address,
        )
        .await?;
    redirect_response(&redirect.location, Some(clear_state_cookie()))
}

/// Exchanges a one-use OAuth handoff code for session credentials.
///
/// Unauthenticated. The response is marked `Cache-Control: no-store` to avoid caching
/// credentials. Invalid, expired, or reused codes yield 401.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `payload` - Handoff code produced by the callback.
///
/// # Returns
/// The exchanged session payload, uncached.
///
/// # Errors
/// Returns [`AppError`] when the code is invalid, expired, or reused.
#[utoipa::path(
    post,
    path = "/api/v1/auth/oauth/exchange",
    security(()),
    request_body = OAuthExchangeRequestDto,
    responses(
        (status = 200, description = "Exchanged one-use OAuth handoff", body = OAuthExchangeResponseDto),
        (status = 401, description = "Invalid, expired, or reused exchange code")
    )
)]
pub async fn exchange_handoff(
    State(state): State<AppState>,
    Json(payload): Json<OAuthExchangeRequestDto>,
) -> Result<Response> {
    let exchanged = oauth_service(&state)?.exchange(&payload.code).await?;
    let mut response = Json(exchanged).into_response();
    response
        .headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    Ok(response)
}

/// Lists external identities linked to the authenticated account.
///
/// Requires authentication.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller whose identities are listed.
///
/// # Returns
/// The caller's linked OAuth identities.
///
/// # Errors
/// Returns [`AppError`] when OAuth is unconfigured or the service query fails.
#[utoipa::path(
    get,
    path = "/api/v1/auth/oauth/accounts",
    responses(
        (status = 200, description = "Linked external identities", body = [OAuthIdentityDto]),
        (status = 401, description = "Unauthorized")
    )
)]
pub async fn list_accounts(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<Vec<OAuthIdentityDto>>> {
    Ok(Json(
        oauth_service(&state)?
            .list_identities(&auth_user.user_id)
            .await?,
    ))
}

/// Unlinks an external identity from the authenticated account.
///
/// Requires authentication. Returns 204 on success, 404 when the identity is not linked,
/// and 409 when removing it would leave the account without a usable sign-in method.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller unlinking the identity.
/// * `identity_id` - Linked identity id from the path.
///
/// # Returns
/// `204 No Content` after unlinking.
///
/// # Errors
/// Returns [`AppError`] for not-found, last-sign-in-method conflicts, or service failures.
#[utoipa::path(
    delete,
    path = "/api/v1/auth/oauth/accounts/{identity_id}",
    params(("identity_id" = String, Path, description = "Linked identity id")),
    responses(
        (status = 204, description = "Identity unlinked"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Identity not found"),
        (status = 409, description = "Cannot remove the last usable sign-in method")
    )
)]
pub async fn unlink_account(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(identity_id): Path<String>,
) -> Result<StatusCode> {
    oauth_service(&state)?
        .unlink_identity(&auth_user.user_id, &identity_id)
        .await?;
    Ok(StatusCode::NO_CONTENT)
}

/// Lists configured OAuth providers with secrets redacted.
///
/// Requires authentication and admin privileges via [`verify_admin`]; non-admins get 403.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller whose admin role is verified.
///
/// # Returns
/// Provider configurations safe to expose to admins.
///
/// # Errors
/// Returns [`AppError::Forbidden`] for non-admins and propagates service failures.
#[utoipa::path(
    get,
    path = "/api/v1/admin/oauth/providers",
    responses(
        (status = 200, description = "Configured OAuth providers (secrets redacted)", body = [OAuthProviderAdminDto]),
        (status = 403, description = "Forbidden")
    )
)]
pub async fn admin_list_providers(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<Vec<OAuthProviderAdminDto>>> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    Ok(Json(oauth_service(&state)?.list_admin_providers().await?))
}

/// Creates or updates an OAuth provider configuration.
///
/// Requires authentication and admin privileges. The provider key comes from the path;
/// omitted fields in the payload preserve their stored values. Validation errors yield
/// 400 and non-admins 403.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller whose admin role is verified.
/// * `provider_key` - Provider key from the path.
/// * `payload` - Provider configuration; omitted fields are preserved.
///
/// # Returns
/// The saved provider configuration with secrets redacted.
///
/// # Errors
/// Returns [`AppError`] for validation failures, forbidden callers, or service errors.
#[utoipa::path(
    put,
    path = "/api/v1/admin/oauth/providers/{provider_key}",
    params(("provider_key" = String, Path, description = "OAuth provider key")),
    request_body = OAuthProviderUpsertRequestDto,
    responses(
        (status = 200, description = "OAuth provider saved; omitted fields preserved", body = OAuthProviderAdminDto),
        (status = 400, description = "Validation error"),
        (status = 403, description = "Forbidden")
    )
)]
pub async fn admin_upsert_provider(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(provider_key): Path<String>,
    Json(payload): Json<OAuthProviderUpsertRequestDto>,
) -> Result<Json<OAuthProviderAdminDto>> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    Ok(Json(
        oauth_service(&state)?
            .upsert_admin_provider(&provider_key, payload)
            .await?,
    ))
}

/// Deletes an OAuth provider configuration.
///
/// Requires authentication and admin privileges. Returns 204 on success, 403 for
/// non-admins, and 404 when the provider does not exist.
///
/// # Arguments
/// * `state` - Application state providing the OAuth service.
/// * `auth_user` - Authenticated caller whose admin role is verified.
/// * `provider_key` - Provider key from the path.
///
/// # Returns
/// `204 No Content` after deletion.
///
/// # Errors
/// Returns [`AppError`] for forbidden callers, missing providers, or service failures.
#[utoipa::path(
    delete,
    path = "/api/v1/admin/oauth/providers/{provider_key}",
    params(("provider_key" = String, Path, description = "OAuth provider key")),
    responses(
        (status = 204, description = "OAuth provider deleted"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "Provider not found")
    )
)]
pub async fn admin_delete_provider(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(provider_key): Path<String>,
) -> Result<StatusCode> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    oauth_service(&state)?
        .delete_admin_provider(&provider_key)
        .await?;
    Ok(StatusCode::NO_CONTENT)
}
