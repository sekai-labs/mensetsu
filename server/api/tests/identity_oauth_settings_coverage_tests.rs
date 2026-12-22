mod mock_grpc_server;

use std::collections::HashMap;
use std::sync::Arc;

use axum::{
    body::Body,
    extract::{Query, State},
    http::{header, HeaderMap, Request, StatusCode},
    response::{IntoResponse, Response},
    routing::{get, post},
    Router,
};
use chrono::{Duration, Utc};
use jsonwebtoken::{encode, Algorithm, EncodingKey, Header};
use mensetsu_api::{
    contexts::{
        identity::{
            application::{
                dtos::{Login2faRequestDto, LoginRequestDto, RegisterRequestDto},
                oauth_dtos::{
                    OAuthCallbackQuery, OAuthExchangeRequestDto, OAuthExchangeResponseDto,
                    OAuthIdentityDto, OAuthLinkStartResponseDto, OAuthProviderAdminDto,
                    OAuthProviderSummaryDto,
                },
                oauth_service::{CallbackErrorCode, OAuthService},
                IdentityService,
            },
            domain::{
                hasher::Argon2PasswordHasher,
                oauth::{
                    claim_bool, claim_string, code_challenge_s256, generate_code_verifier,
                    generate_handoff_code, generate_state_token, hash_handoff_code, json_bool,
                    normalize_issuer, optional_trimmed, sanitize_display_name,
                    validate_id_token_claims, validate_redirect_uri, verify_nonce, AudienceClaim,
                    AuthHandoff, IdTokenClaims, OAuthFlowPurpose, OAuthFlowState, OAuthIntent,
                    OAuthProviderConfig, OAuthProviderType, UserOAuthIdentity,
                },
                repository::{
                    AuthHandoffRepository, AuthSessionRepository, OAuthFlowRepository,
                    OAuthProviderRepository, UserOAuthIdentityRepository, UserRepository,
                },
                token::{Temp2faClaims, TokenService},
                AuthSession, Email, SessionId, User, UserId, UserRole, UserStatus,
            },
            infrastructure::{
                oauth_http::{EndpointValidator, OAuthHttpClient, OAuthProviderClient},
                oauth_repository::{
                    SurrealAuthHandoffRepository, SurrealOAuthFlowRepository,
                    SurrealOAuthProviderRepository, SurrealUserOAuthIdentityRepository,
                },
                SurrealAuthSessionRepository, SurrealUserRepository,
            },
        },
        workflow::{application::WorkflowService, infrastructure::SurrealWorkflowRunRepository},
        workspace::{
            application::WorkspaceService,
            infrastructure::{db::DatabasePool, SurrealWorkspaceRepository},
        },
    },
    interfaces::http::{create_router, workspaces::AppState},
    shared::{config::AppConfig, encryption::CryptoService, error::AppError},
};
use parking_lot::Mutex;
use serde_json::{json, Value};
use tower::ServiceExt;
use uuid::Uuid;

const TEST_JWT_SECRET: &str = "r1-coverage-jwt-secret-minimum-32-bytes-long!";
const TEST_ENCRYPTION_KEY: &str = "r1-coverage-encryption-key-minimum-32-bytes!!";
const TEST_INTERNAL_TOKEN: &str = "r1-coverage-internal-service-token";

const ED25519_PRIVATE_KEY_1_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIIJKmdLDOu7evRAiTSR3eGiSxjhu3Jj63ZTdB0GEQq4B\n-----END PRIVATE KEY-----\n";
const ED25519_PUBLIC_KEY_1_X: &str = "G6ARHIO9BgBtHjONzOXAqSwQJK5Ev5xCGWDIvNYG3n4";

const ED25519_PRIVATE_KEY_2_PEM: &str = "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIEjeVVPZ9h+UoUEzMgdOg4AKYRRkGDJvJ833h1k5hyww\n-----END PRIVATE KEY-----\n";
const ED25519_PUBLIC_KEY_2_X: &str = "ZiinmEiUgKDhqgff4tOnfj1oFIHCoaCwBpLupf3BA0Y";

struct TestApp {
    router: Router,
    db: DatabasePool,
    state: AppState,
    config: AppConfig,
    _grpc_handle: tokio::task::JoinHandle<()>,
}

async fn build_test_app(
    oauth_allowlist: Vec<String>,
    web_callback_url: Option<String>,
    oauth_enabled: bool,
) -> TestApp {
    let (grpc_url, _grpc_state, grpc_handle) =
        mock_grpc_server::start_dynamic_mock_grpc_server("r1_ws".into()).await;
    let mut config = AppConfig::from_env();
    config.surreal_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    config.surreal_db = format!("test_db_{}", Uuid::new_v4().simple());
    config.intelligence_grpc_url = grpc_url;
    config.internal_service_token = TEST_INTERNAL_TOKEN.to_string();
    config.jwt_secret = TEST_JWT_SECRET.to_string();
    config.encryption_key = TEST_ENCRYPTION_KEY.to_string();
    config.allowed_private_hosts = oauth_allowlist.clone();
    config.oauth_web_callback_url = web_callback_url.clone();

    let db = DatabasePool::connect(&config)
        .await
        .expect("SurrealDB must connect");
    let ws_repo = Arc::new(SurrealWorkspaceRepository::new((*db.client).clone()));
    let grpc_client = Arc::new(
        mensetsu_api::interfaces::grpc::GrpcClient::connect(&config)
            .await
            .expect("GrpcClient must connect"),
    );
    let storage = Arc::new(
        mensetsu_api::contexts::workspace::infrastructure::storage::ResumeObjectStore::from_config(
            &config,
        )
        .await
        .expect("S3 signer must initialize"),
    );
    let token_service = TokenService::new(
        &config.jwt_secret,
        config.access_token_ttl_seconds,
        config.refresh_token_ttl_seconds,
    );
    let identity_service = Arc::new(IdentityService::new(
        Arc::new(SurrealUserRepository::new(db.client.clone())),
        Arc::new(SurrealAuthSessionRepository::new(db.client.clone())),
        Arc::new(Argon2PasswordHasher::new()),
        token_service.clone(),
    ));
    let oauth_service = if oauth_enabled {
        Some(Arc::new(OAuthService::new(
            Arc::new(SurrealOAuthProviderRepository::new(db.client.clone())),
            Arc::new(SurrealUserOAuthIdentityRepository::new(db.client.clone())),
            Arc::new(SurrealOAuthFlowRepository::new(db.client.clone())),
            Arc::new(SurrealAuthHandoffRepository::new(db.client.clone())),
            Arc::new(SurrealUserRepository::new(db.client.clone())),
            Arc::new(SurrealAuthSessionRepository::new(db.client.clone())),
            token_service,
            CryptoService::new(&config.encryption_key),
            Arc::new(OAuthHttpClient::new(oauth_allowlist)),
            config.oauth_state_ttl_seconds,
            config.oauth_handoff_ttl_seconds,
            web_callback_url,
        )))
    } else {
        None
    };

    let state = AppState {
        db: db.clone(),
        config: config.clone(),
        identity_service,
        oauth_service,
        workspace_service: Arc::new(WorkspaceService::new(ws_repo.clone())),
        workflow_service: Arc::new(WorkflowService::new(
            Arc::new(SurrealWorkflowRunRepository::new((*db.client).clone())),
            ws_repo,
        )),
        grpc_client,
        storage,
        metrics: Arc::new(mensetsu_api::interfaces::http::metrics::MetricsCollector::new()),
    };
    let router = create_router(state.clone());
    TestApp {
        router,
        db,
        state,
        config,
        _grpc_handle: grpc_handle,
    }
}

async fn send(router: &Router, req: Request<Body>) -> (StatusCode, HeaderMap, Vec<u8>) {
    let resp = router.clone().oneshot(req).await.unwrap();
    let status = resp.status();
    let headers = resp.headers().clone();
    let body = axum::body::to_bytes(resp.into_body(), usize::MAX)
        .await
        .unwrap()
        .to_vec();
    (status, headers, body)
}

fn authed(method: &'static str, uri: &str, token: &str) -> axum::http::request::Builder {
    Request::builder()
        .method(method)
        .uri(uri)
        .header("authorization", format!("Bearer {token}"))
}

async fn register_user(router: &Router, email: &str, name: &str) -> (String, String, String) {
    let (status, _, body) = send(
        router,
        Request::post("/api/v1/auth/register")
            .header("content-type", "application/json")
            .header("user-agent", "r1-test-agent")
            .header("x-forwarded-for", "203.0.113.10")
            .body(Body::from(
                json!({
                    "email": email,
                    "password": "Password123!",
                    "name": name
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(
        status,
        StatusCode::CREATED,
        "{}",
        String::from_utf8_lossy(&body)
    );
    let val: Value = serde_json::from_slice(&body).unwrap();
    (
        val["user"]["id"].as_str().unwrap().to_string(),
        val["access_token"].as_str().unwrap().to_string(),
        val["refresh_token"].as_str().unwrap().to_string(),
    )
}

async fn promote_admin(db: &DatabasePool, user_id: &str) {
    db.client
        .query("UPDATE type::record('user', $uid) SET role = 'admin';")
        .bind(("uid", user_id.to_string()))
        .await
        .unwrap()
        .check()
        .unwrap();
}

fn compute_totp(secret_base32: &str, email: &str) -> String {
    let secret = totp_rs::Secret::try_from_base32(secret_base32).unwrap();
    let totp = totp_rs::Builder::new()
        .with_secret(secret.as_bytes().to_vec())
        .with_issuer(Some("Mensetsu"))
        .with_account_name(email)
        .build()
        .unwrap();
    totp.generate_current().to_string()
}

#[derive(Clone)]
enum DiscoveryMode {
    Valid,
    MismatchIssuer,
    MissingUserinfo,
    MissingJwks,
    UnsafeJwks,
    MissingFields,
    HttpError(StatusCode),
    NonJson,
    InvalidJson,
    Oversized,
}

#[derive(Clone)]
enum TokenMode {
    Json(Value),
    Form(String),
    NonJsonText(String),
    InvalidJson,
    HttpError(StatusCode),
}

#[derive(Clone)]
enum JwksMode {
    MultiKey,
    SingleKey,
    InvalidJson,
}

#[derive(Clone)]
enum SimpleJsonMode {
    Json(Value),
    InvalidJson,
    HttpError(StatusCode),
}

#[derive(Clone)]
struct MockOAuthBehavior {
    discovery: DiscoveryMode,
    jwks: JwksMode,
    token: TokenMode,
    userinfo: SimpleJsonMode,
    emails: SimpleJsonMode,
    last_userinfo_accept: Option<String>,
    last_userinfo_query: Option<String>,
    last_nonce: Option<String>,
    auto_id_token_sub: Option<String>,
    auto_id_token_email: Option<String>,
    auto_id_token_verified: bool,
    auto_id_token_name: Option<String>,
    auto_id_token_client_id: Option<String>,
}

impl Default for MockOAuthBehavior {
    fn default() -> Self {
        Self {
            discovery: DiscoveryMode::Valid,
            jwks: JwksMode::MultiKey,
            token: TokenMode::Json(json!({
                "access_token": "mock_access_token_123",
                "token_type": "Bearer"
            })),
            userinfo: SimpleJsonMode::Json(json!({
                "sub": "oidc-sub-1",
                "email": "oidc@example.com",
                "email_verified": true,
                "name": "OIDC User"
            })),
            emails: SimpleJsonMode::Json(json!([
                { "email": "primary@example.com", "primary": true, "verified": true }
            ])),
            last_userinfo_accept: None,
            last_userinfo_query: None,
            last_nonce: None,
            auto_id_token_sub: None,
            auto_id_token_email: None,
            auto_id_token_verified: true,
            auto_id_token_name: None,
            auto_id_token_client_id: None,
        }
    }
}

#[derive(Clone)]
struct MockOAuthServerState {
    base_url: String,
    behavior: Arc<Mutex<MockOAuthBehavior>>,
}

struct MockOAuthServer {
    base_url: String,
    behavior: Arc<Mutex<MockOAuthBehavior>>,
    handle: tokio::task::JoinHandle<()>,
}

impl Drop for MockOAuthServer {
    fn drop(&mut self) {
        self.handle.abort();
    }
}

fn sign_ed25519_id_token(
    private_pem: &str,
    kid: Option<&str>,
    claims: &IdTokenClaims,
) -> String {
    let mut header = Header::new(Algorithm::EdDSA);
    header.kid = kid.map(str::to_string);
    let key = EncodingKey::from_ed_pem(private_pem.as_bytes()).unwrap();
    encode(&header, claims, &key).unwrap()
}

fn sign_hs256_id_token(claims: &IdTokenClaims) -> String {
    let header = Header::new(Algorithm::HS256);
    let key = EncodingKey::from_secret(b"disallowed-hs256-secret");
    encode(&header, claims, &key).unwrap()
}

async fn mock_discovery(State(state): State<MockOAuthServerState>) -> Response {
    let mode = state.behavior.lock().discovery.clone();
    let base = &state.base_url;
    match mode {
        DiscoveryMode::Valid => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "issuer": base,
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "jwks_uri": format!("{base}/jwks.json")
            })
            .to_string(),
        )
            .into_response(),
        DiscoveryMode::MismatchIssuer => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "issuer": "http://127.0.0.1:1/wrong",
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "jwks_uri": format!("{base}/jwks.json")
            })
            .to_string(),
        )
            .into_response(),
        DiscoveryMode::MissingUserinfo => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "issuer": base,
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "jwks_uri": format!("{base}/jwks.json")
            })
            .to_string(),
        )
            .into_response(),
        DiscoveryMode::MissingJwks => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "issuer": base,
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo")
            })
            .to_string(),
        )
            .into_response(),
        DiscoveryMode::UnsafeJwks => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "issuer": base,
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "jwks_uri": "http://169.254.169.254/jwks.json"
            })
            .to_string(),
        )
            .into_response(),
        DiscoveryMode::MissingFields => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({ "issuer": base }).to_string(),
        )
            .into_response(),
        DiscoveryMode::HttpError(status) => (status, "upstream error").into_response(),
        DiscoveryMode::NonJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "text/plain")],
            "plain text",
        )
            .into_response(),
        DiscoveryMode::InvalidJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            "{not-json",
        )
            .into_response(),
        DiscoveryMode::Oversized => {
            let big = "a".repeat(1024 * 1024 + 64);
            (
                StatusCode::OK,
                [(header::CONTENT_TYPE, "application/json")],
                big,
            )
                .into_response()
        }
    }
}

async fn mock_jwks(State(state): State<MockOAuthServerState>) -> Response {
    let mode = state.behavior.lock().jwks.clone();
    match mode {
        JwksMode::MultiKey => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "keys": [
                    {
                        "kty": "OKP",
                        "crv": "Ed25519",
                        "x": ED25519_PUBLIC_KEY_1_X,
                        "kid": "key-1",
                        "alg": "EdDSA",
                        "use": "sig"
                    },
                    {
                        "kty": "OKP",
                        "crv": "Ed25519",
                        "x": ED25519_PUBLIC_KEY_2_X,
                        "kid": "key-2",
                        "alg": "EdDSA",
                        "use": "sig"
                    }
                ]
            })
            .to_string(),
        )
            .into_response(),
        JwksMode::SingleKey => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "keys": [
                    {
                        "kty": "OKP",
                        "crv": "Ed25519",
                        "x": ED25519_PUBLIC_KEY_1_X,
                        "kid": "key-1",
                        "alg": "EdDSA",
                        "use": "sig"
                    }
                ]
            })
            .to_string(),
        )
            .into_response(),
        JwksMode::InvalidJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({ "keys": "not-an-array" }).to_string(),
        )
            .into_response(),
    }
}

async fn mock_token(State(state): State<MockOAuthServerState>) -> Response {
    let behavior = state.behavior.lock().clone();
    if let (Some(sub), Some(nonce), Some(client_id)) = (
        behavior.auto_id_token_sub.clone(),
        behavior.last_nonce.clone(),
        behavior.auto_id_token_client_id.clone(),
    ) {
        let claims = IdTokenClaims {
            iss: state.base_url.clone(),
            aud: AudienceClaim::Single(client_id),
            sub,
            exp: (Utc::now() + Duration::minutes(10)).timestamp(),
            iat: Utc::now().timestamp(),
            nonce: Some(nonce),
            email: behavior.auto_id_token_email.clone(),
            email_verified: Some(Value::Bool(behavior.auto_id_token_verified)),
            name: behavior.auto_id_token_name.clone(),
            preferred_username: None,
        };
        let id_token = sign_ed25519_id_token(ED25519_PRIVATE_KEY_1_PEM, Some("key-1"), &claims);
        return (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            json!({
                "access_token": "mock_oidc_access_token",
                "token_type": "Bearer",
                "id_token": id_token
            })
            .to_string(),
        )
            .into_response();
    }

    match behavior.token {
        TokenMode::Json(val) => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            val.to_string(),
        )
            .into_response(),
        TokenMode::Form(body) => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/x-www-form-urlencoded")],
            body,
        )
            .into_response(),
        TokenMode::NonJsonText(body) => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "text/plain")],
            body,
        )
            .into_response(),
        TokenMode::InvalidJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            "{broken-json",
        )
            .into_response(),
        TokenMode::HttpError(status) => (status, "token error").into_response(),
    }
}

async fn mock_userinfo(
    State(state): State<MockOAuthServerState>,
    headers: HeaderMap,
    Query(params): Query<HashMap<String, String>>,
) -> Response {
    let mode = {
        let mut b = state.behavior.lock();
        b.last_userinfo_accept = headers
            .get(header::ACCEPT)
            .and_then(|v| v.to_str().ok())
            .map(str::to_string);
        b.last_userinfo_query = if params.is_empty() {
            None
        } else {
            Some(
                params
                    .iter()
                    .map(|(k, v)| format!("{k}={v}"))
                    .collect::<Vec<_>>()
                    .join("&"),
            )
        };
        b.userinfo.clone()
    };
    match mode {
        SimpleJsonMode::Json(val) => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            val.to_string(),
        )
            .into_response(),
        SimpleJsonMode::InvalidJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            "{invalid",
        )
            .into_response(),
        SimpleJsonMode::HttpError(status) => (status, "userinfo error").into_response(),
    }
}

async fn mock_emails(State(state): State<MockOAuthServerState>) -> Response {
    let mode = state.behavior.lock().emails.clone();
    match mode {
        SimpleJsonMode::Json(val) => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            val.to_string(),
        )
            .into_response(),
        SimpleJsonMode::InvalidJson => (
            StatusCode::OK,
            [(header::CONTENT_TYPE, "application/json")],
            "{invalid",
        )
            .into_response(),
        SimpleJsonMode::HttpError(status) => (status, "emails error").into_response(),
    }
}

async fn start_mock_oauth_server() -> MockOAuthServer {
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let base_url = format!("http://127.0.0.1:{}", addr.port());
    let behavior = Arc::new(Mutex::new(MockOAuthBehavior::default()));
    let state = MockOAuthServerState {
        base_url: base_url.clone(),
        behavior: behavior.clone(),
    };
    let app = Router::new()
        .route("/.well-known/openid-configuration", get(mock_discovery))
        .route("/jwks.json", get(mock_jwks))
        .route("/token", post(mock_token))
        .route("/userinfo", get(mock_userinfo))
        .route("/user/emails", get(mock_emails))
        .with_state(state);
    let handle = tokio::spawn(async move {
        axum::serve(listener, app).await.unwrap();
    });
    MockOAuthServer {
        base_url,
        behavior,
        handle,
    }
}

fn extract_query_param(url_str: &str, key: &str) -> Option<String> {
    let url = reqwest::Url::parse(url_str).ok()?;
    url.query_pairs()
        .find(|(k, _)| k == key)
        .map(|(_, v)| v.into_owned())
}

fn extract_cookie_value(headers: &HeaderMap, name: &str) -> Option<String> {
    for value in headers.get_all(header::SET_COOKIE) {
        if let Ok(s) = value.to_str() {
            if let Some(first) = s.split(';').next() {
                if let Some((k, v)) = first.split_once('=') {
                    if k.trim() == name {
                        return Some(v.trim().to_string());
                    }
                }
            }
        }
    }
    None
}

#[test]
fn domain_identity_and_token_unit_coverage() {
    let uid = UserId::default();
    assert!(!uid.to_string().is_empty());
    let sid = SessionId::default();
    assert!(!sid.to_string().is_empty());

    let email = Email::new("  Alice.Test@Example.COM ").unwrap();
    assert_eq!(email.as_str(), "alice.test@example.com");
    assert_eq!(email.to_string(), "alice.test@example.com");
    assert!(Email::new("nope").is_err());
    assert!(Email::new("a@b").is_err());
    assert!(Email::new("a.b").is_err());

    assert_eq!(UserStatus::default(), UserStatus::Active);
    assert_eq!(UserStatus::Active.to_string(), "active");
    assert_eq!(UserStatus::Suspended.to_string(), "suspended");

    assert_eq!(UserRole::default(), UserRole::Member);
    assert_eq!(UserRole::Admin.to_string(), "admin");
    assert_eq!(UserRole::Member.to_string(), "member");

    assert!(User::new(email.clone(), "   ".into(), "hash".into(), UserRole::Member).is_err());
    let user = User::new(email, " Alice ".into(), "hash".into(), UserRole::Admin).unwrap();
    assert_eq!(user.name, "Alice");
    assert!(!user.totp_enabled);

    let mut active_session = AuthSession::new(
        uid.clone(),
        "hash1".into(),
        600,
        Some("ua".into()),
        Some("1.2.3.4".into()),
    );
    assert!(active_session.is_active());
    active_session.revoked = true;
    assert!(!active_session.is_active());

    let expired_session = AuthSession::new(uid.clone(), "hash2".into(), -10, None, None);
    assert!(!expired_session.is_active());

    let ts = TokenService::new(TEST_JWT_SECRET, 300, 3600);
    assert_eq!(ts.refresh_ttl_seconds(), 3600);
    let access = ts.generate_access_token(&uid, &sid).unwrap();
    let claims = ts.verify_access_token(&access).unwrap();
    assert_eq!(claims.sub, uid.0);
    assert_eq!(claims.sid, sid.0);
    assert!(ts.verify_access_token("not-a-valid-jwt").is_err());

    let temp = ts.generate_temp_2fa_token(&uid).unwrap();
    assert_eq!(ts.verify_temp_2fa_token(&temp).unwrap(), uid);
    assert!(ts.verify_temp_2fa_token("invalid.token.value").is_err());

    let bad_purpose_claims = Temp2faClaims {
        sub: uid.0.clone(),
        purpose: "wrong_purpose".into(),
        exp: (Utc::now() + Duration::minutes(5)).timestamp(),
        iat: Utc::now().timestamp(),
    };
    let bad_purpose_jwt = encode(
        &Header::default(),
        &bad_purpose_claims,
        &EncodingKey::from_secret(TEST_JWT_SECRET.as_bytes()),
    )
    .unwrap();
    assert!(ts.verify_temp_2fa_token(&bad_purpose_jwt).is_err());

    let r1 = TokenService::generate_refresh_token();
    assert_eq!(r1.len(), 64);
    assert_eq!(
        TokenService::hash_refresh_token(&r1),
        TokenService::hash_refresh_token(&r1)
    );
}

#[test]
fn domain_oauth_and_dtos_unit_coverage() {
    assert_eq!(
        OAuthProviderType::parse(" GOOGLE "),
        Some(OAuthProviderType::Google)
    );
    assert_eq!(
        OAuthProviderType::parse("github"),
        Some(OAuthProviderType::Github)
    );
    assert_eq!(
        OAuthProviderType::parse("Facebook"),
        Some(OAuthProviderType::Facebook)
    );
    assert_eq!(
        OAuthProviderType::parse("oidc"),
        Some(OAuthProviderType::Oidc)
    );
    assert_eq!(
        OAuthProviderType::parse("oauth2"),
        Some(OAuthProviderType::OAuth2)
    );
    assert_eq!(OAuthProviderType::parse("unknown"), None);
    assert_eq!(OAuthProviderType::default(), OAuthProviderType::OAuth2);

    assert!(OAuthProviderType::Google.is_oidc());
    assert!(OAuthProviderType::Oidc.is_oidc());
    assert!(!OAuthProviderType::Github.is_oidc());
    assert!(!OAuthProviderType::Facebook.is_oidc());
    assert!(!OAuthProviderType::OAuth2.is_oidc());

    assert_eq!(
        OAuthProviderType::Google.default_issuer(),
        Some("https://accounts.google.com")
    );
    assert_eq!(OAuthProviderType::Github.default_issuer(), None);

    for ptype in [
        OAuthProviderType::Google,
        OAuthProviderType::Github,
        OAuthProviderType::Facebook,
        OAuthProviderType::Oidc,
        OAuthProviderType::OAuth2,
    ] {
        assert!(!ptype.default_scopes().is_empty());
    }

    assert!(OAuthProviderType::Github
        .default_authorization_endpoint()
        .is_some());
    assert!(OAuthProviderType::Facebook
        .default_authorization_endpoint()
        .is_some());
    assert!(OAuthProviderType::OAuth2
        .default_authorization_endpoint()
        .is_none());

    assert!(OAuthProviderType::Github.default_token_endpoint().is_some());
    assert!(OAuthProviderType::Facebook
        .default_token_endpoint()
        .is_some());
    assert!(OAuthProviderType::Google.default_token_endpoint().is_none());

    assert!(OAuthProviderType::Github
        .default_userinfo_endpoint()
        .is_some());
    assert!(OAuthProviderType::Facebook
        .default_userinfo_endpoint()
        .is_some());
    assert!(OAuthProviderType::Oidc
        .default_userinfo_endpoint()
        .is_none());

    assert!(OAuthProviderType::Github.default_email_endpoint().is_some());
    assert!(OAuthProviderType::Facebook
        .default_email_endpoint()
        .is_none());

    assert_eq!(OAuthIntent::default(), OAuthIntent::Login);
    assert_eq!(OAuthFlowPurpose::default(), OAuthFlowPurpose::Login);
    assert_eq!(
        OAuthFlowPurpose::from(OAuthIntent::Login).as_str(),
        "login"
    );
    assert_eq!(OAuthFlowPurpose::from(OAuthIntent::Link).as_str(), "link");

    let cfg = OAuthProviderConfig {
        provider_key: "google".into(),
        name: "Google".into(),
        provider_type: OAuthProviderType::Google,
        issuer: Some("https://accounts.google.com".into()),
        client_id: "cid".into(),
        encrypted_client_secret: "SUPER_SECRET_CIPHERTEXT".into(),
        redirect_uri: "https://app.example.com/callback".into(),
        scopes: vec!["openid".into()],
        authorization_endpoint: None,
        token_endpoint: None,
        userinfo_endpoint: None,
        email_endpoint: None,
        jwks_uri: None,
        subject_claim: None,
        email_claim: None,
        name_claim: None,
        email_verified_claim: None,
        is_enabled: true,
        created_at: Utc::now(),
        updated_at: Utc::now(),
    };
    let debug_str = format!("{cfg:?}");
    assert!(debug_str.contains("[REDACTED]"));
    assert!(!debug_str.contains("SUPER_SECRET_CIPHERTEXT"));
    assert!(cfg.is_oidc());

    let flow = OAuthFlowState::new(
        "google".into(),
        OAuthFlowPurpose::Login,
        None,
        "enc_v".into(),
        Some("nonce1".into()),
        "https://app.example.com/cb".into(),
        300,
    );
    assert!(!flow.used);
    assert_eq!(flow.state.len(), 64);

    let uid = UserId::default();
    let identity = UserOAuthIdentity::new(
        uid.clone(),
        "github".into(),
        "gh-42".into(),
        Some("gh@example.com".into()),
        true,
        Some("Octo".into()),
    );
    let identity_dto = OAuthIdentityDto::from(identity.clone());
    assert_eq!(identity_dto.subject, "gh-42");
    assert_eq!(identity_dto.provider_key, "github");
    assert!(identity_dto.email_verified);

    let handoff_code = generate_handoff_code();
    assert_eq!(handoff_code.len(), 64);
    let hashed = hash_handoff_code(&handoff_code);
    assert_eq!(hashed.len(), 64);
    let handoff = AuthHandoff::new(uid, hashed, "enc_payload".into(), 60);
    assert!(!handoff.used);

    assert_eq!(generate_state_token().len(), 64);
    let verifier = generate_code_verifier();
    assert_eq!(verifier.len(), 64);
    assert!(!code_challenge_s256(&verifier).is_empty());

    assert!(verify_nonce("abc123", Some("abc123")));
    assert!(!verify_nonce("abc123", Some("xyz789")));
    assert!(!verify_nonce("abc123", Some("short")));
    assert!(!verify_nonce("abc123", None));

    assert_eq!(
        normalize_issuer("  https://issuer.example.com/// "),
        "https://issuer.example.com"
    );

    assert!(validate_redirect_uri("https://app.example.com/cb").is_ok());
    assert!(validate_redirect_uri("http://localhost:3001/cb").is_ok());
    assert!(validate_redirect_uri("not a url").is_err());
    assert!(validate_redirect_uri("ftp://app.example.com/cb").is_err());
    assert!(validate_redirect_uri("https://user@app.example.com/cb").is_err());
    assert!(validate_redirect_uri("https://:pass@app.example.com/cb").is_err());
    assert!(validate_redirect_uri("https://app.example.com/cb#frag").is_err());

    let single_aud = AudienceClaim::Single("client-1".into());
    assert!(single_aud.contains("client-1"));
    assert!(!single_aud.contains("client-2"));
    let multi_aud = AudienceClaim::Multiple(vec!["a".into(), "client-1".into()]);
    assert!(multi_aud.contains("client-1"));
    assert!(!multi_aud.contains("client-2"));

    let now = Utc::now();
    let base_claims = IdTokenClaims {
        iss: "https://idp.example.com/".into(),
        aud: AudienceClaim::Multiple(vec!["cid-1".into(), "cid-2".into()]),
        sub: "sub-123".into(),
        exp: (now + Duration::minutes(5)).timestamp(),
        iat: now.timestamp(),
        nonce: Some("nonce-xyz".into()),
        email: Some("  User@Example.COM ".into()),
        email_verified: Some(json!("true")),
        name: None,
        preferred_username: Some("pref_user".into()),
    };
    let validated = validate_id_token_claims(
        &base_claims,
        "https://idp.example.com",
        "cid-1",
        "nonce-xyz",
        now,
        60,
    )
    .unwrap();
    assert_eq!(validated.subject, "sub-123");
    assert_eq!(validated.email.as_deref(), Some("user@example.com"));
    assert!(validated.email_verified);
    assert_eq!(validated.display_name.as_deref(), Some("pref_user"));

    assert!(validate_id_token_claims(
        &base_claims,
        "https://other.example.com",
        "cid-1",
        "nonce-xyz",
        now,
        60
    )
    .is_err());
    assert!(validate_id_token_claims(
        &base_claims,
        "https://idp.example.com",
        "wrong-cid",
        "nonce-xyz",
        now,
        60
    )
    .is_err());
    let mut empty_sub = base_claims.clone();
    empty_sub.sub = "   ".into();
    assert!(validate_id_token_claims(
        &empty_sub,
        "https://idp.example.com",
        "cid-1",
        "nonce-xyz",
        now,
        60
    )
    .is_err());
    let mut expired = base_claims.clone();
    expired.exp = (now - Duration::seconds(120)).timestamp();
    assert!(validate_id_token_claims(
        &expired,
        "https://idp.example.com",
        "cid-1",
        "nonce-xyz",
        now,
        60
    )
    .is_err());
    assert!(validate_id_token_claims(
        &base_claims,
        "https://idp.example.com",
        "cid-1",
        "wrong-nonce",
        now,
        60
    )
    .is_err());

    assert!(json_bool(Some(&json!(true))));
    assert!(!json_bool(Some(&json!(false))));
    assert!(json_bool(Some(&json!("TRUE"))));
    assert!(!json_bool(Some(&json!("false"))));
    assert!(!json_bool(Some(&json!(1))));
    assert!(!json_bool(None));

    assert_eq!(claim_string(Some(&json!("  hello  "))), Some("hello".into()));
    assert_eq!(claim_string(Some(&json!("   "))), None);
    assert_eq!(claim_string(Some(&json!(12345))), Some("12345".into()));
    assert_eq!(claim_string(Some(&json!(true))), None);
    assert_eq!(claim_string(None), None);

    assert!(claim_bool(Some(&json!(true)), false));
    assert!(claim_bool(Some(&json!("true")), false));
    assert!(claim_bool(Some(&json!(1)), false));
    assert!(!claim_bool(Some(&json!(0)), true));
    assert!(claim_bool(None, true));
    assert!(!claim_bool(Some(&json!({})), false));

    assert_eq!(
        sanitize_display_name(Some("  Jane\n\t\x07Doe  ".into())),
        Some("JaneDoe".into())
    );
    assert_eq!(sanitize_display_name(Some("\n\t  ".into())), None);
    assert_eq!(sanitize_display_name(None), None);
    let long_name = "x".repeat(200);
    assert_eq!(sanitize_display_name(Some(long_name)).unwrap().len(), 120);

    assert_eq!(optional_trimmed(Some("  ok  ".into())), Some("ok".into()));
    assert_eq!(optional_trimmed(Some("   ".into())), None);
    assert_eq!(optional_trimmed(None), None);

    for (variant, expected) in [
        (CallbackErrorCode::Denied, "oauth_denied"),
        (CallbackErrorCode::StateInvalid, "state_invalid"),
        (CallbackErrorCode::EmailUnverified, "email_unverified"),
        (CallbackErrorCode::AccountExists, "account_exists"),
        (CallbackErrorCode::LastSignInMethod, "last_sign_in_method"),
        (CallbackErrorCode::OAuthFailed, "oauth_failed"),
    ] {
        assert_eq!(variant.as_str(), expected);
    }

    let summary = OAuthProviderSummaryDto {
        provider_key: "google".into(),
        name: "Google".into(),
        provider_type: OAuthProviderType::Google,
    };
    let _ = serde_json::to_string(&summary).unwrap();
    let link_resp = OAuthLinkStartResponseDto {
        authorization_url: "https://idp.example.com/auth".into(),
    };
    let _ = serde_json::to_string(&link_resp).unwrap();
    let ex_req = OAuthExchangeRequestDto { code: "c".into() };
    let _ = serde_json::to_string(&ex_req).unwrap();
    let cb_q = OAuthCallbackQuery::default();
    assert!(cb_q.code.is_none());
}

#[tokio::test]
async fn identity_and_oauth_repositories_coverage() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;
    let user_repo = SurrealUserRepository::new(app.db.client.clone());
    let session_repo = SurrealAuthSessionRepository::new(app.db.client.clone());
    let provider_repo = SurrealOAuthProviderRepository::new(app.db.client.clone());
    let identity_repo = SurrealUserOAuthIdentityRepository::new(app.db.client.clone());
    let flow_repo = SurrealOAuthFlowRepository::new(app.db.client.clone());
    let handoff_repo = SurrealAuthHandoffRepository::new(app.db.client.clone());

    let mut admin = User::new(
        Email::new("repo-admin@example.com").unwrap(),
        "Repo Admin".into(),
        "hash_a".into(),
        UserRole::Admin,
    )
    .unwrap();
    admin.totp_enabled = true;
    admin.totp_secret = Some("JBSWY3DPEHPK3PXP".into());
    user_repo.save(&admin).await.unwrap();

    let mut suspended = User::new(
        Email::new("repo-susp@example.com").unwrap(),
        "Suspended User".into(),
        "hash_s".into(),
        UserRole::Member,
    )
    .unwrap();
    suspended.status = UserStatus::Suspended;
    user_repo.save(&suspended).await.unwrap();

    let fetched_admin = user_repo
        .find_by_id(&UserId(format!("user:{}", admin.id.0)))
        .await
        .unwrap()
        .unwrap();
    assert_eq!(fetched_admin.role, UserRole::Admin);
    assert!(fetched_admin.totp_enabled);
    assert_eq!(fetched_admin.status, UserStatus::Active);

    let fetched_susp = user_repo
        .find_by_email(&Email::new("repo-susp@example.com").unwrap())
        .await
        .unwrap()
        .unwrap();
    assert_eq!(fetched_susp.status, UserStatus::Suspended);
    assert!(user_repo
        .find_by_id(&UserId("nonexistent".into()))
        .await
        .unwrap()
        .is_none());
    assert!(user_repo
        .find_by_email(&Email::new("nobody@example.com").unwrap())
        .await
        .unwrap()
        .is_none());

    let s1 = AuthSession::new(admin.id.clone(), "hash_s1".into(), 600, Some("ua1".into()), None);
    let s2 = AuthSession::new(admin.id.clone(), "hash_s2".into(), 600, None, Some("1.1.1.1".into()));
    session_repo.save(&s1).await.unwrap();
    session_repo.save(&s2).await.unwrap();

    let found_s1 = session_repo.find_by_id(&s1.id).await.unwrap().unwrap();
    assert_eq!(found_s1.user_id, admin.id);
    assert!(session_repo
        .find_by_id(&SessionId("missing".into()))
        .await
        .unwrap()
        .is_none());

    let found_by_hash = session_repo
        .find_by_token_hash("hash_s1")
        .await
        .unwrap()
        .unwrap();
    assert_eq!(found_by_hash.id, s1.id);

    session_repo
        .update_token_hash(&s1.id, "hash_s1_rot", Utc::now() + Duration::seconds(900))
        .await
        .unwrap();
    assert!(session_repo
        .find_by_token_hash("hash_s1")
        .await
        .unwrap()
        .is_none());
    assert!(session_repo
        .find_by_token_hash("hash_s1_rot")
        .await
        .unwrap()
        .is_some());

    session_repo.revoke(&s1.id).await.unwrap();
    assert!(session_repo
        .find_by_token_hash("hash_s1_rot")
        .await
        .unwrap()
        .is_none());

    session_repo.revoke_all_for_user(&admin.id).await.unwrap();
    assert!(session_repo
        .find_by_token_hash("hash_s2")
        .await
        .unwrap()
        .is_none());

    for (key, ptype, enabled) in [
        ("google", OAuthProviderType::Google, true),
        ("github", OAuthProviderType::Github, true),
        ("facebook", OAuthProviderType::Facebook, false),
        ("corp-oidc", OAuthProviderType::Oidc, true),
        ("custom-oauth", OAuthProviderType::OAuth2, false),
    ] {
        let cfg = OAuthProviderConfig {
            provider_key: key.into(),
            name: format!("Name {key}"),
            provider_type: ptype,
            issuer: Some("https://issuer.example.com".into()),
            client_id: format!("cid_{key}"),
            encrypted_client_secret: "enc_secret".into(),
            redirect_uri: "https://app.example.com/cb".into(),
            scopes: ptype.default_scopes(),
            authorization_endpoint: Some("https://issuer.example.com/auth".into()),
            token_endpoint: Some("https://issuer.example.com/token".into()),
            userinfo_endpoint: Some("https://issuer.example.com/userinfo".into()),
            email_endpoint: Some("https://issuer.example.com/emails".into()),
            jwks_uri: Some("https://issuer.example.com/jwks".into()),
            subject_claim: Some("sub".into()),
            email_claim: Some("email".into()),
            name_claim: Some("name".into()),
            email_verified_claim: Some("email_verified".into()),
            is_enabled: enabled,
            created_at: Utc::now(),
            updated_at: Utc::now(),
        };
        provider_repo.save(&cfg).await.unwrap();
    }

    assert_eq!(provider_repo.list_all().await.unwrap().len(), 5);
    assert_eq!(provider_repo.list_enabled().await.unwrap().len(), 3);
    assert!(provider_repo.find_by_key("google").await.unwrap().is_some());
    assert!(provider_repo.find_by_key("missing").await.unwrap().is_none());
    assert!(provider_repo.delete("facebook").await.unwrap());
    assert!(!provider_repo.delete("facebook").await.unwrap());

    let id1 = UserOAuthIdentity::new(
        admin.id.clone(),
        "google".into(),
        "sub-1".into(),
        Some("a@example.com".into()),
        true,
        Some("Admin".into()),
    );
    identity_repo.save(&id1).await.unwrap();
    assert_eq!(identity_repo.count_for_user(&admin.id).await.unwrap(), 1);
    assert_eq!(identity_repo.list_for_user(&admin.id).await.unwrap().len(), 1);
    assert!(identity_repo
        .find_by_provider_subject("google", "sub-1")
        .await
        .unwrap()
        .is_some());
    assert!(identity_repo
        .find_by_provider_subject("google", "missing")
        .await
        .unwrap()
        .is_none());
    assert!(identity_repo.find_by_id(&id1.id).await.unwrap().is_some());
    assert!(identity_repo.find_by_id("nonexistent").await.unwrap().is_none());
    identity_repo.touch_last_login(&id1.id).await.unwrap();

    let dup = UserOAuthIdentity::new(
        suspended.id.clone(),
        "google".into(),
        "sub-1".into(),
        None,
        false,
        None,
    );
    let dup_res = identity_repo.save(&dup).await;
    assert!(dup_res.is_err());

    assert!(identity_repo.delete(&id1.id).await.unwrap());
    assert!(!identity_repo.delete(&id1.id).await.unwrap());
    assert_eq!(identity_repo.count_for_user(&admin.id).await.unwrap(), 0);

    let login_flow = OAuthFlowState::new(
        "google".into(),
        OAuthFlowPurpose::Login,
        None,
        "enc_ver".into(),
        Some("nonce-a".into()),
        "https://app.example.com/cb".into(),
        300,
    );
    flow_repo.save(&login_flow).await.unwrap();
    let consumed = flow_repo.consume(&login_flow.state).await.unwrap().unwrap();
    assert_eq!(consumed.purpose, OAuthFlowPurpose::Login);
    assert!(consumed.link_user_id.is_none());
    assert!(flow_repo.consume(&login_flow.state).await.unwrap().is_none());

    let link_flow = OAuthFlowState::new(
        "github".into(),
        OAuthFlowPurpose::Link,
        Some(admin.id.clone()),
        "enc_ver2".into(),
        None,
        "https://app.example.com/cb".into(),
        300,
    );
    flow_repo.save(&link_flow).await.unwrap();
    let consumed_link = flow_repo.consume(&link_flow.state).await.unwrap().unwrap();
    assert_eq!(consumed_link.purpose, OAuthFlowPurpose::Link);
    assert_eq!(consumed_link.link_user_id, Some(admin.id.clone()));

    let expired_flow = OAuthFlowState::new(
        "github".into(),
        OAuthFlowPurpose::Login,
        None,
        "enc_ver3".into(),
        None,
        "https://app.example.com/cb".into(),
        -60,
    );
    flow_repo.save(&expired_flow).await.unwrap();
    assert!(flow_repo.consume(&expired_flow.state).await.unwrap().is_none());

    let handoff = AuthHandoff::new(admin.id.clone(), "hash_code_1".into(), "enc_p".into(), 60);
    handoff_repo.save(&handoff).await.unwrap();
    let consumed_h = handoff_repo
        .consume_by_hash("hash_code_1")
        .await
        .unwrap()
        .unwrap();
    assert_eq!(consumed_h.user_id, admin.id);
    assert!(handoff_repo
        .consume_by_hash("hash_code_1")
        .await
        .unwrap()
        .is_none());

    let expired_h = AuthHandoff::new(admin.id, "hash_code_exp".into(), "enc_p".into(), -60);
    handoff_repo.save(&expired_h).await.unwrap();
    assert!(handoff_repo
        .consume_by_hash("hash_code_exp")
        .await
        .unwrap()
        .is_none());
}

#[tokio::test]
async fn oauth_http_client_full_protocol_and_error_paths() {
    let mock = start_mock_oauth_server().await;
    let base = &mock.base_url;

    let strict_client = OAuthHttpClient::new(Vec::new());
    let ssrf_err = <OAuthHttpClient as OAuthProviderClient>::validate_endpoint(
        &strict_client,
        &format!("{base}/token"),
    )
    .await;
    assert!(matches!(ssrf_err, Err(AppError::Forbidden(_))));

    let client = OAuthHttpClient::new(vec!["127.0.0.1".into()]);
    <OAuthHttpClient as EndpointValidator>::validate_endpoint(&client, &format!("{base}/token"))
        .await
        .unwrap();
    <OAuthHttpClient as OAuthProviderClient>::validate_endpoint(&client, &format!("{base}/token"))
        .await
        .unwrap();

    assert!(matches!(
        client.discover("   ").await,
        Err(AppError::Validation(_))
    ));

    let discovered = client.discover(base).await.unwrap();
    assert_eq!(discovered.issuer.as_deref(), Some(base.as_str()));
    assert_eq!(discovered.token_endpoint, format!("{base}/token"));

    for bad_mode in [
        DiscoveryMode::MismatchIssuer,
        DiscoveryMode::MissingUserinfo,
        DiscoveryMode::MissingJwks,
        DiscoveryMode::UnsafeJwks,
        DiscoveryMode::MissingFields,
        DiscoveryMode::HttpError(StatusCode::INTERNAL_SERVER_ERROR),
        DiscoveryMode::NonJson,
        DiscoveryMode::InvalidJson,
        DiscoveryMode::Oversized,
    ] {
        mock.behavior.lock().discovery = bad_mode;
        assert!(matches!(
            client.discover(base).await,
            Err(AppError::ExternalService(_))
        ));
    }
    mock.behavior.lock().discovery = DiscoveryMode::Valid;

    let make_provider = |ptype: OAuthProviderType| OAuthProviderConfig {
        provider_key: "test".into(),
        name: "Test".into(),
        provider_type: ptype,
        issuer: Some(base.clone()),
        client_id: "client-abc".into(),
        encrypted_client_secret: "enc".into(),
        redirect_uri: "http://localhost:3001/cb".into(),
        scopes: ptype.default_scopes(),
        authorization_endpoint: Some(format!("{base}/authorize")),
        token_endpoint: Some(format!("{base}/token")),
        userinfo_endpoint: Some(format!("{base}/userinfo")),
        email_endpoint: Some(format!("{base}/user/emails")),
        jwks_uri: Some(format!("{base}/jwks.json")),
        subject_claim: None,
        email_claim: None,
        name_claim: None,
        email_verified_claim: None,
        is_enabled: true,
        created_at: Utc::now(),
        updated_at: Utc::now(),
    };

    let oidc_provider = make_provider(OAuthProviderType::Oidc);
    let resolved_oidc =
        <OAuthHttpClient as OAuthProviderClient>::resolve_endpoints(&client, &oidc_provider)
            .await
            .unwrap();
    assert_eq!(resolved_oidc.jwks_uri, Some(format!("{base}/jwks.json")));

    let mut oidc_no_issuer = make_provider(OAuthProviderType::Oidc);
    oidc_no_issuer.issuer = None;
    assert!(matches!(
        client.resolve_endpoints(&oidc_no_issuer).await,
        Err(AppError::Validation(_))
    ));

    let oauth2_provider = make_provider(OAuthProviderType::OAuth2);
    let resolved_oauth2 = client.resolve_endpoints(&oauth2_provider).await.unwrap();
    assert_eq!(resolved_oauth2.email_endpoint, Some(format!("{base}/user/emails")));

    let mut missing_auth = make_provider(OAuthProviderType::OAuth2);
    missing_auth.authorization_endpoint = None;
    assert!(matches!(
        client.resolve_endpoints(&missing_auth).await,
        Err(AppError::Validation(_))
    ));
    let mut missing_tok = make_provider(OAuthProviderType::OAuth2);
    missing_tok.token_endpoint = None;
    assert!(matches!(
        client.resolve_endpoints(&missing_tok).await,
        Err(AppError::Validation(_))
    ));
    let mut missing_ui = make_provider(OAuthProviderType::OAuth2);
    missing_ui.userinfo_endpoint = None;
    assert!(matches!(
        client.resolve_endpoints(&missing_ui).await,
        Err(AppError::Validation(_))
    ));

    mock.behavior.lock().token = TokenMode::Json(json!({
        "access_token": "tok_json",
        "token_type": "Bearer",
        "scope": "openid email"
    }));
    let tok = <OAuthHttpClient as OAuthProviderClient>::exchange_code(
        &client,
        &oidc_provider,
        "secret",
        &resolved_oidc,
        "code1",
        "ver1",
        "http://localhost:3001/cb",
    )
    .await
    .unwrap();
    assert_eq!(tok.access_token, "tok_json");

    mock.behavior.lock().token =
        TokenMode::Form("access_token=gho_form%20tok&token_type=bearer&scope=read%3Auser+user%3Aemail&stray".into());
    let tok_form = client
        .exchange_code(
            &oauth2_provider,
            "secret",
            &resolved_oauth2,
            "code2",
            "ver2",
            "http://localhost:3001/cb",
        )
        .await
        .unwrap();
    assert_eq!(tok_form.access_token, "gho_form tok");

    for bad_token in [
        TokenMode::Json(json!({"error": "invalid_grant"})),
        TokenMode::Json(json!({"error": "invalid_client"})),
        TokenMode::Json(json!({"error": "access_denied"})),
        TokenMode::Json(json!({"error": "weird_err"})),
        TokenMode::Json(json!(["not", "object"])),
        TokenMode::Json(json!({"token_type": "Bearer"})),
        TokenMode::Json(json!({"access_token": "   "})),
        TokenMode::NonJsonText("plain-body".into()),
        TokenMode::InvalidJson,
        TokenMode::HttpError(StatusCode::BAD_REQUEST),
    ] {
        mock.behavior.lock().token = bad_token;
        assert!(matches!(
            client
                .exchange_code(
                    &oidc_provider,
                    "secret",
                    &resolved_oidc,
                    "c",
                    "v",
                    "http://localhost:3001/cb"
                )
                .await,
            Err(AppError::ExternalService(_))
        ));
    }

    let gh_provider = make_provider(OAuthProviderType::Github);
    let ui_gh = <OAuthHttpClient as OAuthProviderClient>::fetch_userinfo(
        &client,
        &gh_provider,
        &resolved_oauth2,
        "tok",
    )
    .await
    .unwrap();
    assert_eq!(ui_gh["sub"], "oidc-sub-1");
    assert_eq!(
        mock.behavior.lock().last_userinfo_accept.as_deref(),
        Some("application/vnd.github+json")
    );

    let fb_provider = make_provider(OAuthProviderType::Facebook);
    let _ = client
        .fetch_userinfo(&fb_provider, &resolved_oauth2, "tok")
        .await
        .unwrap();
    assert!(mock
        .behavior
        .lock()
        .last_userinfo_query
        .as_deref()
        .unwrap()
        .contains("fields=id,name,email"));

    let mut fb_ep_with_query = resolved_oauth2.clone();
    fb_ep_with_query.userinfo_endpoint = format!("{base}/userinfo?v=1");
    let _ = client
        .fetch_userinfo(&fb_provider, &fb_ep_with_query, "tok")
        .await
        .unwrap();
    let q = mock.behavior.lock().last_userinfo_query.clone().unwrap();
    assert!(q.contains("v=1") && q.contains("fields=id,name,email"));

    mock.behavior.lock().userinfo = SimpleJsonMode::HttpError(StatusCode::UNAUTHORIZED);
    assert!(matches!(
        client.fetch_userinfo(&oidc_provider, &resolved_oidc, "tok").await,
        Err(AppError::ExternalService(_))
    ));
    mock.behavior.lock().userinfo = SimpleJsonMode::InvalidJson;
    assert!(matches!(
        client.fetch_userinfo(&oidc_provider, &resolved_oidc, "tok").await,
        Err(AppError::ExternalService(_))
    ));

    let emails = <OAuthHttpClient as OAuthProviderClient>::fetch_github_emails(
        &client,
        &resolved_oauth2,
        "tok",
    )
    .await
    .unwrap();
    assert_eq!(emails.len(), 1);

    mock.behavior.lock().emails = SimpleJsonMode::Json(json!({"not": "array"}));
    assert!(matches!(
        client.fetch_github_emails(&resolved_oauth2, "tok").await,
        Err(AppError::ExternalService(_))
    ));
    let mut no_email_ep = resolved_oauth2.clone();
    no_email_ep.email_endpoint = None;
    assert!(matches!(
        client.fetch_github_emails(&no_email_ep, "tok").await,
        Err(AppError::Validation(_))
    ));

    let valid_claims = IdTokenClaims {
        iss: base.clone(),
        aud: AudienceClaim::Single("client-abc".into()),
        sub: "sub-999".into(),
        exp: (Utc::now() + Duration::minutes(5)).timestamp(),
        iat: Utc::now().timestamp(),
        nonce: Some("nonce-ok".into()),
        email: Some("ok@example.com".into()),
        email_verified: Some(json!(true)),
        name: Some("OK User".into()),
        preferred_username: None,
    };

    let signed_with_kid =
        sign_ed25519_id_token(ED25519_PRIVATE_KEY_1_PEM, Some("key-1"), &valid_claims);
    let validated = <OAuthHttpClient as OAuthProviderClient>::validate_id_token(
        &client,
        &oidc_provider,
        &resolved_oidc,
        &signed_with_kid,
        "nonce-ok",
    )
    .await
    .unwrap();
    assert_eq!(validated.subject, "sub-999");

    let signed_no_kid = sign_ed25519_id_token(ED25519_PRIVATE_KEY_1_PEM, None, &valid_claims);
    assert!(matches!(
        client
            .validate_id_token(&oidc_provider, &resolved_oidc, &signed_no_kid, "nonce-ok")
            .await,
        Err(AppError::Unauthorized(_))
    ));

    mock.behavior.lock().jwks = JwksMode::SingleKey;
    let validated_single = client
        .validate_id_token(&oidc_provider, &resolved_oidc, &signed_no_kid, "nonce-ok")
        .await
        .unwrap();
    assert_eq!(validated_single.subject, "sub-999");

    mock.behavior.lock().jwks = JwksMode::MultiKey;
    let signed_unknown_kid =
        sign_ed25519_id_token(ED25519_PRIVATE_KEY_1_PEM, Some("missing-kid"), &valid_claims);
    assert!(matches!(
        client
            .validate_id_token(
                &oidc_provider,
                &resolved_oidc,
                &signed_unknown_kid,
                "nonce-ok"
            )
            .await,
        Err(AppError::Unauthorized(_))
    ));

    let signed_wrong_key =
        sign_ed25519_id_token(ED25519_PRIVATE_KEY_2_PEM, Some("key-1"), &valid_claims);
    assert!(matches!(
        client
            .validate_id_token(
                &oidc_provider,
                &resolved_oidc,
                &signed_wrong_key,
                "nonce-ok"
            )
            .await,
        Err(AppError::Unauthorized(_))
    ));

    assert!(matches!(
        client
            .validate_id_token(&oidc_provider, &resolved_oidc, "not-a-jwt", "nonce-ok")
            .await,
        Err(AppError::Unauthorized(_))
    ));

    let hs256_jwt = sign_hs256_id_token(&valid_claims);
    assert!(matches!(
        client
            .validate_id_token(&oidc_provider, &resolved_oidc, &hs256_jwt, "nonce-ok")
            .await,
        Err(AppError::Unauthorized(_))
    ));

    mock.behavior.lock().jwks = JwksMode::InvalidJson;
    assert!(matches!(
        client
            .validate_id_token(&oidc_provider, &resolved_oidc, &signed_with_kid, "nonce-ok")
            .await,
        Err(AppError::ExternalService(_))
    ));

    let mut no_jwks_ep = resolved_oidc.clone();
    no_jwks_ep.jwks_uri = None;
    assert!(matches!(
        client
            .validate_id_token(&oidc_provider, &no_jwks_ep, &signed_with_kid, "nonce-ok")
            .await,
        Err(AppError::Validation(_))
    ));

    let mut no_iss_ep = resolved_oidc.clone();
    no_iss_ep.issuer = None;
    assert!(matches!(
        client
            .validate_id_token(&oidc_no_issuer, &no_iss_ep, &signed_with_kid, "nonce-ok")
            .await,
        Err(AppError::Validation(_))
    ));
}

#[tokio::test]
async fn auth_http_and_identity_service_full_lifecycle() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/register")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": "bad-email", "password": "short", "name": "A"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    let email = "alice@example.com";
    let (user_id, access_token, refresh_token) = register_user(&app.router, email, "Alice").await;

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/register")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": email, "password": "Password123!", "name": "Alice Dup"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    let (status, _, body) = send(
        &app.router,
        authed("GET", "/api/v1/auth/me", &access_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let me: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(me["user"]["email"], email);

    let (status, _, _) = send(
        &app.router,
        Request::get("/api/v1/auth/me").body(Body::empty()).unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": "not-an-email", "password": "Password123!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": "unknown@example.com", "password": "Password123!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": email, "password": "WrongPassword!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, login_headers, login_body) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .header("x-real-ip", "198.51.100.7")
            .body(Body::from(
                json!({"email": email, "password": "Password123!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(extract_cookie_value(&login_headers, "mensetsu_access").is_some());
    assert!(extract_cookie_value(&login_headers, "mensetsu_refresh").is_some());
    let login_json: Value = serde_json::from_slice(&login_body).unwrap();
    let second_refresh = login_json["refresh_token"].as_str().unwrap().to_string();

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, ref_headers, ref_body) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .header("content-type", "application/json")
            .body(Body::from(json!({"refresh_token": refresh_token}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(extract_cookie_value(&ref_headers, "mensetsu_refresh").is_some());
    let rotated_refresh = serde_json::from_slice::<Value>(&ref_body).unwrap()["refresh_token"]
        .as_str()
        .unwrap()
        .to_string();

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .header("content-type", "application/json")
            .body(Body::from(json!({"refresh_token": refresh_token}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, cookie_ref_body) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .header("cookie", format!("other=1; mensetsu_refresh={rotated_refresh}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let access_after_refresh = serde_json::from_slice::<Value>(&cookie_ref_body).unwrap()
        ["access_token"]
        .as_str()
        .unwrap()
        .to_string();

    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/verify", &access_after_refresh)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": "123456"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    let (status, _, body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/disable", &access_after_refresh)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": "123456"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["totp_enabled"],
        false
    );

    let (status, _, setup_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/setup", &access_after_refresh)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let setup_val: Value = serde_json::from_slice(&setup_body).unwrap();
    let totp_secret = setup_val["secret"].as_str().unwrap().to_string();
    assert!(setup_val["qr_code_data_url"]
        .as_str()
        .unwrap()
        .starts_with("data:image/png;base64,"));
    assert!(setup_val["otpauth_url"]
        .as_str()
        .unwrap()
        .starts_with("otpauth://"));

    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/verify", &access_after_refresh)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": "000000"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let valid_code = compute_totp(&totp_secret, email);
    let (status, _, enabled_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/verify", &access_after_refresh)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": valid_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&enabled_body).unwrap()["totp_enabled"],
        true
    );

    let (status, login_2fa_headers, login_2fa_body) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": email, "password": "Password123!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(login_2fa_headers.get(header::SET_COOKIE).is_none());
    let challenge: Value = serde_json::from_slice(&login_2fa_body).unwrap();
    assert_eq!(challenge["requires_2fa"], true);
    let temp_token = challenge["temp_token"].as_str().unwrap().to_string();

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login-2fa")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"temp_token": "bad-token", "code": "123456"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login-2fa")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"temp_token": temp_token, "code": "000000"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let valid_code_2 = compute_totp(&totp_secret, email);
    let (status, l2fa_headers, l2fa_body) = send(
        &app.router,
        Request::post("/api/v1/auth/login-2fa")
            .header("content-type", "application/json")
            .header("user-agent", "2fa-agent")
            .header("x-forwarded-for", "203.0.113.55")
            .body(Body::from(
                json!({"temp_token": temp_token, "code": valid_code_2}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(extract_cookie_value(&l2fa_headers, "mensetsu_access").is_some());
    let l2fa_access = serde_json::from_slice::<Value>(&l2fa_body).unwrap()["access_token"]
        .as_str()
        .unwrap()
        .to_string();

    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/disable", &l2fa_access)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": "000000"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let disable_code = compute_totp(&totp_secret, email);
    let (status, _, dis_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/disable", &l2fa_access)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": disable_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&dis_body).unwrap()["totp_enabled"],
        false
    );

    let temp_no_secret = app
        .state
        .identity_service
        .token_service()
        .generate_temp_2fa_token(&UserId(user_id.clone()))
        .unwrap();
    let res_no_2fa = app
        .state
        .identity_service
        .login_2fa(
            Login2faRequestDto {
                temp_token: temp_no_secret,
                code: "123456".into(),
            },
            None,
            None,
        )
        .await;
    assert!(matches!(res_no_2fa, Err(AppError::Unauthorized(_))));

    let (status, logout_headers, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/logout", &l2fa_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(logout_headers
        .get_all(header::SET_COOKIE)
        .iter()
        .any(|v| v.to_str().unwrap().contains("Max-Age=0")));

    let (status, logout_all_headers, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/logout-all", &access_after_refresh)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert!(logout_all_headers
        .get_all(header::SET_COOKIE)
        .iter()
        .any(|v| v.to_str().unwrap().contains("Max-Age=0")));

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .header("content-type", "application/json")
            .body(Body::from(json!({"refresh_token": second_refresh}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (_, _, fresh_refresh) = register_user(&app.router, "susp@example.com", "Susp").await;
    app.db
        .client
        .query("UPDATE user SET status = 'suspended' WHERE email = 'susp@example.com';")
        .await
        .unwrap()
        .check()
        .unwrap();
    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/login")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"email": "susp@example.com", "password": "Password123!"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/refresh")
            .header("content-type", "application/json")
            .body(Body::from(json!({"refresh_token": fresh_refresh}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let missing_uid = UserId("missing-user-id".into());
    assert!(matches!(
        app.state.identity_service.get_user_by_id(&missing_uid).await,
        Err(AppError::NotFound(_))
    ));
    assert!(matches!(
        app.state.identity_service.setup_totp(&missing_uid).await,
        Err(AppError::NotFound(_))
    ));
    assert!(matches!(
        app.state
            .identity_service
            .verify_and_enable_totp(&missing_uid, "123456")
            .await,
        Err(AppError::NotFound(_))
    ));
    assert!(matches!(
        app.state
            .identity_service
            .disable_totp(&missing_uid, "123456")
            .await,
        Err(AppError::NotFound(_))
    ));
    let _ = app.state.identity_service.session_repo();

    let exp_raw = TokenService::generate_refresh_token();
    let exp_sess = AuthSession::new(
        UserId(user_id.clone()),
        TokenService::hash_refresh_token(&exp_raw),
        -30,
        None,
        None,
    );
    app.state
        .identity_service
        .session_repo()
        .save(&exp_sess)
        .await
        .unwrap();
    assert!(matches!(
        app.state.identity_service.refresh(&exp_raw).await,
        Err(AppError::Unauthorized(_))
    ));

    let ghost_raw = TokenService::generate_refresh_token();
    let ghost_sess = AuthSession::new(
        missing_uid.clone(),
        TokenService::hash_refresh_token(&ghost_raw),
        600,
        None,
        None,
    );
    app.state
        .identity_service
        .session_repo()
        .save(&ghost_sess)
        .await
        .unwrap();
    assert!(matches!(
        app.state.identity_service.refresh(&ghost_raw).await,
        Err(AppError::Unauthorized(_))
    ));

    let ghost_temp = app
        .state
        .identity_service
        .token_service()
        .generate_temp_2fa_token(&missing_uid)
        .unwrap();
    assert!(matches!(
        app.state
            .identity_service
            .login_2fa(
                Login2faRequestDto {
                    temp_token: ghost_temp,
                    code: "123456".into(),
                },
                None,
                None,
            )
            .await,
        Err(AppError::Unauthorized(_))
    ));

    let _ = app
        .state
        .identity_service
        .register(
            RegisterRequestDto {
                email: "bad".into(),
                password: "short".into(),
                name: "x".into(),
            },
            None,
            None,
        )
        .await
        .unwrap_err();
    let _ = app
        .state
        .identity_service
        .login(
            LoginRequestDto {
                email: "bad".into(),
                password: "p".into(),
            },
            None,
            None,
        )
        .await
        .unwrap_err();
}

#[tokio::test]
async fn oauth_http_and_service_end_to_end_flows() {
    let disabled_app = build_test_app(Vec::new(), None, false).await;
    let (status, _, _) = send(
        &disabled_app.router,
        Request::get("/api/v1/auth/oauth/providers")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE);

    let mock = start_mock_oauth_server().await;
    let base = &mock.base_url;
    let web_cb = "http://localhost:3001/auth/callback";
    let app = build_test_app(vec!["127.0.0.1".into()], Some(web_cb.into()), true).await;

    let (admin_id, admin_token, _) = register_user(&app.router, "admin@example.com", "Admin").await;
    promote_admin(&app.db, &admin_id).await;
    let (_member_id, member_token, _) =
        register_user(&app.router, "member@example.com", "Member").await;

    let (status, _, _) = send(
        &app.router,
        authed("GET", "/api/v1/admin/oauth/providers", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/a", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(json!({}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    for bad_payload in [
        json!({"provider_type": "oidc", "client_secret": "s", "redirect_uri": "http://localhost:3001/cb"}),
        json!({"provider_type": "oidc", "client_id": "c", "redirect_uri": "http://localhost:3001/cb"}),
        json!({"provider_type": "oidc", "client_id": "c", "client_secret": "s"}),
        json!({"provider_type": "oidc", "client_id": "c", "client_secret": "s", "redirect_uri": "ftp://bad/cb"}),
        json!({"provider_type": "oidc", "client_id": "c", "client_secret": "s", "redirect_uri": "http://localhost:3001/cb"}),
        json!({"provider_type": "oauth2", "client_id": "c", "client_secret": "s", "redirect_uri": "http://localhost:3001/cb"}),
        json!({"provider_type": "oauth2", "client_id": "c", "client_secret": "s", "redirect_uri": "http://localhost:3001/cb", "authorization_endpoint": format!("{base}/authorize")}),
        json!({"provider_type": "oauth2", "client_id": "c", "client_secret": "s", "redirect_uri": "http://localhost:3001/cb", "authorization_endpoint": format!("{base}/authorize"), "token_endpoint": format!("{base}/token")}),
    ] {
        let (status, _, _) = send(
            &app.router,
            authed("PUT", "/api/v1/admin/oauth/providers/bad-prov", &admin_token)
                .header("content-type", "application/json")
                .body(Body::from(bad_payload.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
    }

    let (status, _, oidc_body) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/corp-oidc", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "Corp OIDC",
                    "provider_type": "oidc",
                    "issuer": base,
                    "client_id": "oidc-client-1",
                    "client_secret": "oidc-secret-1",
                    "redirect_uri": "http://localhost:3001/api/v1/auth/oauth/callback",
                    "scopes": ["openid", "email", "profile"],
                    "is_enabled": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(
        status,
        StatusCode::OK,
        "{}",
        String::from_utf8_lossy(&oidc_body)
    );
    let oidc_dto: OAuthProviderAdminDto = serde_json::from_slice(&oidc_body).unwrap();
    assert!(oidc_dto.has_client_secret);

    let (status, _, updated_oidc) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/corp-oidc", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "Corp OIDC Updated",
                    "scopes": [],
                    "subject_claim": "   "
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let updated_dto: OAuthProviderAdminDto = serde_json::from_slice(&updated_oidc).unwrap();
    assert_eq!(updated_dto.name, "Corp OIDC Updated");
    assert_eq!(updated_dto.scopes, vec!["openid", "email", "profile"]);
    assert!(updated_dto.subject_claim.is_none());

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/github", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "GitHub",
                    "client_id": "gh-client",
                    "client_secret": "gh-secret",
                    "redirect_uri": "http://localhost:3001/api/v1/auth/oauth/callback",
                    "authorization_endpoint": format!("{base}/authorize"),
                    "token_endpoint": format!("{base}/token"),
                    "userinfo_endpoint": format!("{base}/userinfo"),
                    "email_endpoint": format!("{base}/user/emails"),
                    "is_enabled": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/facebook", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "Facebook",
                    "client_id": "fb-client",
                    "client_secret": "fb-secret",
                    "redirect_uri": "http://localhost:3001/api/v1/auth/oauth/callback",
                    "authorization_endpoint": format!("{base}/authorize"),
                    "token_endpoint": format!("{base}/token"),
                    "userinfo_endpoint": format!("{base}/userinfo"),
                    "is_enabled": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/custom-sso", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "Custom SSO",
                    "client_id": "custom-client",
                    "client_secret": "custom-secret",
                    "redirect_uri": "http://localhost:3001/api/v1/auth/oauth/callback",
                    "authorization_endpoint": format!("{base}/authorize"),
                    "token_endpoint": format!("{base}/token"),
                    "userinfo_endpoint": format!("{base}/userinfo"),
                    "subject_claim": "uid",
                    "email_claim": "mail",
                    "name_claim": "full_name",
                    "email_verified_claim": "verified",
                    "is_enabled": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/admin/oauth/providers/disabled-sso", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "name": "Disabled SSO",
                    "client_id": "d-client",
                    "client_secret": "d-secret",
                    "redirect_uri": "http://localhost:3001/api/v1/auth/oauth/callback",
                    "authorization_endpoint": format!("{base}/authorize"),
                    "token_endpoint": format!("{base}/token"),
                    "userinfo_endpoint": format!("{base}/userinfo"),
                    "is_enabled": false
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, pub_body) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/providers")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let pub_list: Vec<OAuthProviderSummaryDto> = serde_json::from_slice(&pub_body).unwrap();
    assert_eq!(pub_list.len(), 4);

    let (status, _, adm_body) = send(
        &app.router,
        authed("GET", "/api/v1/admin/oauth/providers", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let adm_list: Vec<OAuthProviderAdminDto> = serde_json::from_slice(&adm_body).unwrap();
    assert_eq!(adm_list.len(), 5);

    let (status, _, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/disabled-sso")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, auth_headers, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/corp-oidc")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SEE_OTHER);
    let auth_loc = auth_headers.get(header::LOCATION).unwrap().to_str().unwrap();
    let state_param = extract_query_param(auth_loc, "state").unwrap();
    let nonce_param = extract_query_param(auth_loc, "nonce").unwrap();
    let state_cookie = extract_cookie_value(&auth_headers, "mensetsu_oauth_state").unwrap();
    assert_eq!(state_param, state_cookie);

    {
        let mut b = mock.behavior.lock();
        b.last_nonce = Some(nonce_param);
        b.auto_id_token_sub = Some("oidc-user-1".into());
        b.auto_id_token_email = Some("oidc1@example.com".into());
        b.auto_id_token_verified = true;
        b.auto_id_token_name = Some("OIDC One".into());
        b.auto_id_token_client_id = Some("oidc-client-1".into());
        b.userinfo = SimpleJsonMode::Json(json!({
            "sub": "oidc-user-1",
            "email": "oidc1@example.com",
            "email_verified": true,
            "name": "OIDC One"
        }));
    }

    let (status, cb_headers, _) = send(
        &app.router,
        Request::get(format!(
            "/api/v1/auth/oauth/callback?code=code_ok&state={state_param}"
        ))
        .header("cookie", format!("mensetsu_oauth_state={state_cookie}"))
        .header("user-agent", "oauth-browser")
        .header("x-forwarded-for", "203.0.113.9")
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SEE_OTHER);
    let cb_loc = cb_headers.get(header::LOCATION).unwrap().to_str().unwrap();
    let handoff_code = extract_query_param(cb_loc, "code").unwrap();

    let (status, ex_headers, ex_body) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": handoff_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        ex_headers.get(header::CACHE_CONTROL).unwrap().to_str().unwrap(),
        "no-store"
    );
    let ex_dto: OAuthExchangeResponseDto = serde_json::from_slice(&ex_body).unwrap();
    let oidc_access = ex_dto.access_token.clone().unwrap();
    let oidc_user_id = ex_dto.user.as_ref().unwrap().id.clone();

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": handoff_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": "   "}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);

    let (status, _, acc_body) = send(
        &app.router,
        authed("GET", "/api/v1/auth/oauth/accounts", &oidc_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let accounts: Vec<OAuthIdentityDto> = serde_json::from_slice(&acc_body).unwrap();
    assert_eq!(accounts.len(), 1);
    let oidc_identity_id = accounts[0].id.clone();

    let (status, _, _) = send(
        &app.router,
        authed(
            "DELETE",
            &format!("/api/v1/auth/oauth/accounts/{oidc_identity_id}"),
            &oidc_access,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    let (status, _, _) = send(
        &app.router,
        authed(
            "DELETE",
            &format!("/api/v1/auth/oauth/accounts/{oidc_identity_id}"),
            &member_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/auth/oauth/accounts/missing", &oidc_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let (status, auth_h2, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/corp-oidc")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SEE_OTHER);
    let loc2 = auth_h2.get(header::LOCATION).unwrap().to_str().unwrap();
    let st2 = extract_query_param(loc2, "state").unwrap();
    mock.behavior.lock().last_nonce = extract_query_param(loc2, "nonce");
    let (status, cb_h2, _) = send(
        &app.router,
        Request::get(format!("/api/v1/auth/oauth/callback?code=c2&state={st2}"))
            .header("cookie", format!("mensetsu_oauth_state={st2}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SEE_OTHER);
    let code2 = extract_query_param(
        cb_h2.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .unwrap();
    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": code2}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (_, _, setup_2fa_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/setup", &oidc_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let secret_2fa = serde_json::from_slice::<Value>(&setup_2fa_body).unwrap()["secret"]
        .as_str()
        .unwrap()
        .to_string();
    let totp_code = compute_totp(&secret_2fa, "oidc1@example.com");
    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/auth/2fa/verify", &oidc_access)
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": totp_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (_, auth_h3, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/corp-oidc")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let loc3 = auth_h3.get(header::LOCATION).unwrap().to_str().unwrap();
    let st3 = extract_query_param(loc3, "state").unwrap();
    mock.behavior.lock().last_nonce = extract_query_param(loc3, "nonce");
    let (_, cb_h3, _) = send(
        &app.router,
        Request::get(format!("/api/v1/auth/oauth/callback?code=c3&state={st3}"))
            .header("cookie", format!("mensetsu_oauth_state={st3}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let code3 = extract_query_param(
        cb_h3.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .unwrap();
    let (status, _, ex3_body) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": code3}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let ex3: OAuthExchangeResponseDto = serde_json::from_slice(&ex3_body).unwrap();
    assert!(ex3.requires_2fa);
    assert!(ex3.temp_token.is_some());

    {
        let mut b = mock.behavior.lock();
        b.auto_id_token_sub = None;
        b.token = TokenMode::Json(json!({"access_token": "gh_tok", "token_type": "bearer"}));
        b.userinfo = SimpleJsonMode::Json(json!({"id": 777, "login": "octo"}));
        b.emails = SimpleJsonMode::Json(json!([
            {"email": "sec@example.com", "primary": false, "verified": true}
        ]));
    }
    let (status, gh_auth_h, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/github")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::SEE_OTHER);
    let gh_st = extract_query_param(
        gh_auth_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "state",
    )
    .unwrap();
    let (_, gh_cb_h, _) = send(
        &app.router,
        Request::get(format!("/api/v1/auth/oauth/callback?code=ghc&state={gh_st}"))
            .header("cookie", format!("mensetsu_oauth_state={gh_st}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let gh_code = extract_query_param(
        gh_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .unwrap();
    let (status, _, gh_ex_body) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": gh_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let gh_ex: OAuthExchangeResponseDto = serde_json::from_slice(&gh_ex_body).unwrap();
    assert_eq!(gh_ex.user.as_ref().unwrap().email, "sec@example.com");
    assert_eq!(gh_ex.user.as_ref().unwrap().name, "octo");

    {
        let mut b = mock.behavior.lock();
        b.userinfo = SimpleJsonMode::Json(json!({
            "id": "fb-101",
            "name": "FB User",
            "email": "fb@example.com"
        }));
    }
    let (_, fb_auth_h, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/facebook")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let fb_st = extract_query_param(
        fb_auth_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "state",
    )
    .unwrap();
    let (_, fb_cb_h, _) = send(
        &app.router,
        Request::get(format!("/api/v1/auth/oauth/callback?code=fbc&state={fb_st}"))
            .header("cookie", format!("mensetsu_oauth_state={fb_st}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert!(extract_query_param(
        fb_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .is_some());

    {
        let mut b = mock.behavior.lock();
        b.userinfo = SimpleJsonMode::Json(json!({
            "uid": "custom-101",
            "mail": "custom-sso@example.com",
            "verified": true
        }));
    }
    let (_, cs_auth_h, _) = send(
        &app.router,
        Request::get("/api/v1/auth/oauth/authorize/custom-sso")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let cs_st = extract_query_param(
        cs_auth_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "state",
    )
    .unwrap();
    let (_, cs_cb_h, _) = send(
        &app.router,
        Request::get(format!("/api/v1/auth/oauth/callback?code=csc&state={cs_st}"))
            .header("cookie", format!("mensetsu_oauth_state={cs_st}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let cs_code = extract_query_param(
        cs_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .unwrap();
    let (status, _, cs_ex_body) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": cs_code}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let cs_ex: OAuthExchangeResponseDto = serde_json::from_slice(&cs_ex_body).unwrap();
    assert_eq!(cs_ex.user.as_ref().unwrap().name, "custom-sso");

    {
        let mut b = mock.behavior.lock();
        b.userinfo = SimpleJsonMode::Json(json!({
            "id": 9001,
            "name": "Linked GH",
            "email": "linked-gh@example.com"
        }));
        b.emails = SimpleJsonMode::Json(json!([
            {"email": "linked-gh@example.com", "primary": true, "verified": true}
        ]));
    }
    let (status, _, link_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/oauth/link/github", &oidc_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let link_resp: OAuthLinkStartResponseDto = serde_json::from_slice(&link_body).unwrap();
    let link_st = extract_query_param(&link_resp.authorization_url, "state").unwrap();
    let (_, link_cb_h, _) = send(
        &app.router,
        Request::get(format!(
            "/api/v1/auth/oauth/callback?code=lc&state={link_st}"
        ))
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    let link_handoff = extract_query_param(
        link_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .unwrap();
    let (status, _, link_ex_body) = send(
        &app.router,
        Request::post("/api/v1/auth/oauth/exchange")
            .header("content-type", "application/json")
            .body(Body::from(json!({"code": link_handoff}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let link_ex: OAuthExchangeResponseDto = serde_json::from_slice(&link_ex_body).unwrap();
    let gh_linked_id = link_ex.linked_identity.unwrap().id;

    let (_, _, relink_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/oauth/link/github", &oidc_access)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let relink_st = extract_query_param(
        serde_json::from_slice::<Value>(&relink_body).unwrap()["authorization_url"]
            .as_str()
            .unwrap(),
        "state",
    )
    .unwrap();
    let (_, relink_cb_h, _) = send(
        &app.router,
        Request::get(format!(
            "/api/v1/auth/oauth/callback?code=rlc&state={relink_st}"
        ))
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert!(extract_query_param(
        relink_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
        "code",
    )
    .is_some());

    let (_, _, steal_body) = send(
        &app.router,
        authed("POST", "/api/v1/auth/oauth/link/github", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let steal_st = extract_query_param(
        serde_json::from_slice::<Value>(&steal_body).unwrap()["authorization_url"]
            .as_str()
            .unwrap(),
        "state",
    )
    .unwrap();
    let (_, steal_cb_h, _) = send(
        &app.router,
        Request::get(format!(
            "/api/v1/auth/oauth/callback?code=sc&state={steal_st}"
        ))
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(
        extract_query_param(
            steal_cb_h.get(header::LOCATION).unwrap().to_str().unwrap(),
            "error"
        )
        .as_deref(),
        Some("account_exists")
    );

    let (status, _, _) = send(
        &app.router,
        authed(
            "DELETE",
            &format!("/api/v1/auth/oauth/accounts/{gh_linked_id}"),
            &oidc_access,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/admin/oauth/providers/disabled-sso", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/admin/oauth/providers/disabled-sso", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NO_CONTENT);

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/admin/oauth/providers/disabled-sso", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::NOT_FOUND);

    let _ = oidc_user_id;
}

#[tokio::test]
async fn oauth_callback_error_branches_and_edge_cases() {
    let mock = start_mock_oauth_server().await;
    let base = &mock.base_url;
    let web_cb = "http://localhost:3001/auth/callback";
    let app = build_test_app(vec!["127.0.0.1".into()], Some(web_cb.into()), true).await;
    let svc = app.state.oauth_service.as_ref().unwrap();

    let (admin_id, admin_token, _) = register_user(&app.router, "admin2@example.com", "Admin2").await;
    promote_admin(&app.db, &admin_id).await;
    let (_, _, _) = register_user(&app.router, "existing@example.com", "Existing").await;

    for (key, payload) in [
        (
            "corp-oidc",
            json!({
                "name": "OIDC",
                "provider_type": "oidc",
                "issuer": base,
                "client_id": "cid-oidc",
                "client_secret": "sec",
                "redirect_uri": "http://localhost:3001/cb",
                "is_enabled": true
            }),
        ),
        (
            "github",
            json!({
                "name": "GitHub",
                "client_id": "cid-gh",
                "client_secret": "sec",
                "redirect_uri": "http://localhost:3001/cb",
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "email_endpoint": format!("{base}/user/emails"),
                "is_enabled": true
            }),
        ),
        (
            "facebook",
            json!({
                "name": "Facebook",
                "client_id": "cid-fb",
                "client_secret": "sec",
                "redirect_uri": "http://localhost:3001/cb",
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "is_enabled": true
            }),
        ),
        (
            "custom-o2",
            json!({
                "name": "O2",
                "client_id": "cid-o2",
                "client_secret": "sec",
                "redirect_uri": "http://localhost:3001/cb",
                "authorization_endpoint": format!("{base}/authorize"),
                "token_endpoint": format!("{base}/token"),
                "userinfo_endpoint": format!("{base}/userinfo"),
                "is_enabled": true
            }),
        ),
    ] {
        let (status, _, _) = send(
            &app.router,
            authed("PUT", &format!("/api/v1/admin/oauth/providers/{key}"), &admin_token)
                .header("content-type", "application/json")
                .body(Body::from(payload.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::OK);
    }

    let r = svc.handle_callback(None, None, None, None, None, None).await.unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("state_invalid"));

    let r = svc
        .handle_callback(Some("c"), Some("unknown-state"), None, Some("unknown-state"), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("state_invalid"));

    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, None, None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("state_invalid"));

    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some("mismatch"), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("state_invalid"));

    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(None, Some(&s.state), Some("access_denied"), Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_denied"));

    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(None, Some(&s.state), Some("server_error"), Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(None, Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.auto_id_token_sub = None;
        b.token = TokenMode::Json(json!({"access_token": "tok_no_id"}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.last_nonce = extract_query_param(&s.authorization_url, "nonce");
        b.auto_id_token_sub = Some("sub-a".into());
        b.auto_id_token_email = Some("sub-a@example.com".into());
        b.auto_id_token_verified = true;
        b.auto_id_token_client_id = Some("cid-oidc".into());
        b.userinfo = SimpleJsonMode::Json(json!({"email": "no-sub@example.com"}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.last_nonce = extract_query_param(&s.authorization_url, "nonce");
        b.userinfo = SimpleJsonMode::Json(json!({"sub": "different-sub"}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.last_nonce = extract_query_param(&s.authorization_url, "nonce");
        b.auto_id_token_sub = Some("sub-conflict".into());
        b.auto_id_token_email = Some("existing@example.com".into());
        b.auto_id_token_verified = true;
        b.userinfo = SimpleJsonMode::Json(json!({"sub": "sub-conflict"}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("account_exists"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.last_nonce = extract_query_param(&s.authorization_url, "nonce");
        b.auto_id_token_sub = Some("sub-unver".into());
        b.auto_id_token_email = Some("unver@example.com".into());
        b.auto_id_token_verified = false;
        b.userinfo = SimpleJsonMode::Json(json!({"sub": "sub-unver", "email_verified": false}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("email_unverified"));

    let s = svc.begin_login("corp-oidc").await.unwrap();
    {
        let mut b = mock.behavior.lock();
        b.last_nonce = extract_query_param(&s.authorization_url, "nonce");
        b.auto_id_token_sub = Some("sub-no-email".into());
        b.auto_id_token_email = None;
        b.userinfo = SimpleJsonMode::Json(json!({"sub": "sub-no-email"}));
    }
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("email_unverified"));

    {
        let mut b = mock.behavior.lock();
        b.auto_id_token_sub = None;
        b.token = TokenMode::Json(json!({"access_token": "tok_gh"}));
        b.userinfo = SimpleJsonMode::Json(json!({"id": 55, "email": "unver-gh@example.com"}));
        b.emails = SimpleJsonMode::HttpError(StatusCode::FORBIDDEN);
    }
    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("email_unverified"));

    mock.behavior.lock().userinfo = SimpleJsonMode::Json(json!({"login": "noid"}));
    let s = svc.begin_login("github").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("facebook").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s = svc.begin_login("custom-o2").await.unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s.state), None, Some(&s.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let (susp_id, susp_tok, _) = register_user(&app.router, "susp-link@example.com", "SuspLink").await;
    let (_, _, link_b) = send(
        &app.router,
        authed("POST", "/api/v1/auth/oauth/link/facebook", &susp_tok)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let susp_link_st = extract_query_param(
        serde_json::from_slice::<Value>(&link_b).unwrap()["authorization_url"]
            .as_str()
            .unwrap(),
        "state",
    )
    .unwrap();
    app.db
        .client
        .query("UPDATE type::record('user', $uid) SET status = 'suspended';")
        .bind(("uid", susp_id))
        .await
        .unwrap()
        .check()
        .unwrap();
    mock.behavior.lock().userinfo =
        SimpleJsonMode::Json(json!({"id": "fb-susp", "email": "fb-susp@example.com", "name": "S"}));
    let r = svc
        .handle_callback(Some("c"), Some(&susp_link_st), None, None, None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let s_dis = svc.begin_login("facebook").await.unwrap();
    app.db
        .client
        .query("UPDATE oauth_provider SET is_enabled = false WHERE provider_key = 'facebook';")
        .await
        .unwrap()
        .check()
        .unwrap();
    let r = svc
        .handle_callback(Some("c"), Some(&s_dis.state), None, Some(&s_dis.state), None, None)
        .await
        .unwrap();
    assert_eq!(extract_query_param(&r.location, "error").as_deref(), Some("oauth_failed"));

    let no_cb_svc = OAuthService::new(
        Arc::new(SurrealOAuthProviderRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserOAuthIdentityRepository::new(app.db.client.clone())),
        Arc::new(SurrealOAuthFlowRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthHandoffRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthSessionRepository::new(app.db.client.clone())),
        TokenService::new(TEST_JWT_SECRET, 900, 3600),
        CryptoService::new(TEST_ENCRYPTION_KEY),
        Arc::new(OAuthHttpClient::new(vec!["127.0.0.1".into()])),
        600,
        60,
        None,
    );
    let no_cb_res = no_cb_svc
        .handle_callback(None, None, None, None, None, None)
        .await;
    assert!(matches!(no_cb_res, Err(AppError::ServiceUnavailable(_))));

    let bad_cb_svc = OAuthService::new(
        Arc::new(SurrealOAuthProviderRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserOAuthIdentityRepository::new(app.db.client.clone())),
        Arc::new(SurrealOAuthFlowRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthHandoffRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthSessionRepository::new(app.db.client.clone())),
        TokenService::new(TEST_JWT_SECRET, 900, 3600),
        CryptoService::new(TEST_ENCRYPTION_KEY),
        Arc::new(OAuthHttpClient::new(vec!["127.0.0.1".into()])),
        600,
        60,
        Some("https://user:pass@localhost:3001/cb".into()),
    );
    let bad_cb_res = bad_cb_svc
        .handle_callback(None, None, None, None, None, None)
        .await;
    assert!(matches!(bad_cb_res, Err(AppError::ServiceUnavailable(_))));

    let invalid_parse_cb_svc = OAuthService::new(
        Arc::new(SurrealOAuthProviderRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserOAuthIdentityRepository::new(app.db.client.clone())),
        Arc::new(SurrealOAuthFlowRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthHandoffRepository::new(app.db.client.clone())),
        Arc::new(SurrealUserRepository::new(app.db.client.clone())),
        Arc::new(SurrealAuthSessionRepository::new(app.db.client.clone())),
        TokenService::new(TEST_JWT_SECRET, 900, 3600),
        CryptoService::new(TEST_ENCRYPTION_KEY),
        Arc::new(OAuthHttpClient::new(vec!["127.0.0.1".into()])),
        600,
        60,
        Some("not-a-url".into()),
    );
    let invalid_parse_res = invalid_parse_cb_svc
        .handle_callback(None, None, None, None, None, None)
        .await;
    assert!(matches!(
        invalid_parse_res,
        Err(AppError::ServiceUnavailable(_))
    ));
}

#[tokio::test]
async fn setup_status_and_initialize_routes_coverage() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;

    let (status, _, body) = send(
        &app.router,
        Request::get("/api/v1/setup/status")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let st: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(st["is_initialized"], false);
    assert_eq!(st["has_admin"], false);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "Admin",
                    "admin_email": "not-an-email",
                    "admin_password": "Password123!"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "   ",
                    "admin_email": "admin@setup.example",
                    "admin_password": "Password123!"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    let (status, _, init_body) = send(
        &app.router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "Platform Admin",
                    "admin_email": "root@setup.example",
                    "admin_password": "Password123!",
                    "platform_llm_provider": "OpenAI",
                    "platform_llm_api_key": "sk-platform-secret-key-9999",
                    "platform_llm_base_url": "https://api.openai.com/v1"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(
        status,
        StatusCode::CREATED,
        "{}",
        String::from_utf8_lossy(&init_body)
    );
    let init_val: Value = serde_json::from_slice(&init_body).unwrap();
    assert_eq!(init_val["status"], "initialized");
    assert_eq!(init_val["admin_email"], "root@setup.example");

    let (status, _, st2_body) = send(
        &app.router,
        Request::get("/api/v1/setup/status")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let st2: Value = serde_json::from_slice(&st2_body).unwrap();
    assert_eq!(st2["is_initialized"], true);
    assert_eq!(st2["has_admin"], true);

    let (status, _, _) = send(
        &app.router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "Second Admin",
                    "admin_email": "second@setup.example",
                    "admin_password": "Password123!"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::CONFLICT);

    let app_minimal = build_test_app(Vec::new(), None, false).await;
    let (status, _, _) = send(
        &app_minimal.router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "Minimal Admin",
                    "admin_email": "min@setup.example",
                    "admin_password": "Password123!"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED);
}

#[tokio::test]
async fn settings_profile_candidate_llm_providers_routing_and_models_coverage() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;

    let (admin_id, admin_token, _) =
        register_user(&app.router, "set-admin@example.com", "Settings Admin").await;
    promote_admin(&app.db, &admin_id).await;
    let (_member_id, member_token, _) =
        register_user(&app.router, "set-member@example.com", "Settings Member").await;

    let (status, _, prof_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/profile", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let prof: Value = serde_json::from_slice(&prof_body).unwrap();
    assert_eq!(prof["role"], "admin");

    let (status, _, cp_empty_body) = send(
        &app.router,
        authed("GET", "/api/v1/candidate-profile", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let cp_empty: Value = serde_json::from_slice(&cp_empty_body).unwrap();
    assert!(cp_empty["phone"].is_null());

    for invalid_cp in [
        json!({
            "phone": "   ",
            "location": null,
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": [],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": "123",
            "location": null,
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": [],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": "x".repeat(121),
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": [],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": null,
            "linkedin_url": "http://linkedin.com/in/x",
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": [],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": null,
            "linkedin_url": "https://user:pass@linkedin.com/in/x",
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": [],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": null,
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": ["   "],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": null,
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": ["Rust", "rust"],
            "excluded_keywords": [],
            "target_locations": []
        }),
        json!({
            "phone": null,
            "location": null,
            "linkedin_url": null,
            "github_url": null,
            "portfolio_url": null,
            "target_role": null,
            "required_keywords": ["Rust"],
            "excluded_keywords": ["RUST"],
            "target_locations": []
        }),
    ] {
        let (status, _, _) = send(
            &app.router,
            authed("PUT", "/api/v1/candidate-profile", &member_token)
                .header("content-type", "application/json")
                .body(Body::from(invalid_cp.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
    }

    let (status, _, cp_saved_body) = send(
        &app.router,
        authed("PUT", "/api/v1/candidate-profile", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "phone": "+1 (555) 123-4567",
                    "location": "Tokyo",
                    "linkedin_url": "https://linkedin.com/in/member",
                    "github_url": "https://github.com/member",
                    "portfolio_url": "https://member.dev",
                    "target_role": "Staff Engineer",
                    "required_keywords": ["Rust", "Distributed Systems"],
                    "excluded_keywords": ["PHP"],
                    "target_locations": ["Tokyo", "Remote"]
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let cp_saved: Value = serde_json::from_slice(&cp_saved_body).unwrap();
    assert_eq!(cp_saved["location"], "Tokyo");

    let (status, _, cp_get_body) = send(
        &app.router,
        authed("GET", "/api/v1/candidate-profile", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&cp_get_body).unwrap()["target_role"],
        "Staff Engineer"
    );

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"provider": "unknown"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::BAD_REQUEST);

    for (provider, api_key, expected_mask) in [
        ("anthropic", "sk-ant-secret-key-9876", "sk-ant-...9876"),
        ("openai", "sk-openai-key-4321", "sk-...4321"),
        ("ollama", "short", "***"),
        ("custom", "custom-api-token-5555", "...5555"),
    ] {
        let (status, _, body) = send(
            &app.router,
            authed("PUT", "/api/v1/settings/llm", &admin_token)
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({
                        "provider": provider,
                        "api_key": api_key,
                        "base_url": "https://api.example.com/v1",
                        "model_chat": "chat-1",
                        "model_search": "search-1",
                        "model_embed": "embed-1",
                        "is_shared": true
                    })
                    .to_string(),
                ))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let item: Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(item["masked_key"], expected_mask);
        assert_eq!(item["is_shared"], true);
    }

    let (status, _, no_key_body) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider": "openrouter",
                    "base_url": "https://openrouter.ai/api/v1",
                    "is_shared": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let no_key_item: Value = serde_json::from_slice(&no_key_body).unwrap();
    assert_eq!(no_key_item["has_key"], false);
    assert!(no_key_item["masked_key"].is_null());

    let (status, _, partial_body) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider": "openai",
                    "api_key": "   ",
                    "is_shared": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let partial: Value = serde_json::from_slice(&partial_body).unwrap();
    assert_eq!(partial["masked_key"], "sk-...4321");
    assert_eq!(partial["model_chat"], "chat-1");

    let (status, _, admin_llm_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let admin_llm: Vec<Value> = serde_json::from_slice(&admin_llm_body).unwrap();
    assert_eq!(admin_llm.len(), 5);

    let (status, _, member_llm_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let member_llm: Vec<Value> = serde_json::from_slice(&member_llm_body).unwrap();
    let inherited_openai = member_llm
        .iter()
        .find(|i| i["provider"] == "openai")
        .unwrap();
    assert_eq!(inherited_openai["is_inherited"], true);
    assert_eq!(inherited_openai["masked_key"], "sk-*** (Org Shared)");

    let (status, _, member_upsert_body) = send(
        &app.router,
        authed("POST", "/api/v1/settings/llm", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider": "openai",
                    "api_key": "sk-member-key-1111",
                    "is_shared": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let m_up: Value = serde_json::from_slice(&member_upsert_body).unwrap();
    assert_eq!(m_up["is_shared"], false);

    app.db
        .client
        .query("UPDATE user_llm_config SET encrypted_api_key = 'corrupt-ciphertext' WHERE provider = 'custom';")
        .await
        .unwrap()
        .check()
        .unwrap();
    let (status, _, corrupt_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let corrupt_list: Vec<Value> = serde_json::from_slice(&corrupt_body).unwrap();
    let corrupt_custom = corrupt_list
        .iter()
        .find(|i| i["provider"] == "custom")
        .unwrap();
    assert_eq!(corrupt_custom["masked_key"], "sk-***[encrypted]");

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/settings/llm/openai", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let crypto = CryptoService::new(&app.config.encryption_key);
    let enc_sys_key = crypto.encrypt("sk-sys-openai-key").unwrap();
    app.db
        .client
        .query(
            "UPSERT type::record('system_llm_provider', 'openai') SET
                provider_key = 'openai', name = 'OpenAI', base_url = 'https://api.openai.com/v1',
                encrypted_api_key = $k, is_enabled = true, allowed_models = ['gpt-4o'];
             UPSERT type::record('system_llm_provider', 'anthropic') SET
                provider_key = 'anthropic', name = 'Anthropic', base_url = NONE,
                encrypted_api_key = NONE, is_enabled = true, allowed_models = [];",
        )
        .bind(("k", enc_sys_key))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (status, _, prov_body_1) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm/providers", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let provs_1: Vec<Value> = serde_json::from_slice(&prov_body_1).unwrap();
    assert_eq!(
        provs_1.iter().find(|p| p["provider_key"] == "openai").unwrap()["active_key_source"],
        "system"
    );
    assert_eq!(
        provs_1.iter().find(|p| p["provider_key"] == "anthropic").unwrap()["active_key_source"],
        "none"
    );

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "api_key": "sk-user-byok-key",
                    "base_url": "http://169.254.169.254/latest"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::FORBIDDEN);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "api_key": "sk-user-byok-key",
                    "base_url": "http://127.0.0.1:11434/v1"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("POST", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "base_url": "   "
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "base_url": "http://127.0.0.1:11434/v1"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, admin_provs_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm/providers", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let admin_provs: Vec<Value> = serde_json::from_slice(&admin_provs_body).unwrap();
    assert_eq!(
        admin_provs
            .iter()
            .find(|p| p["provider_key"] == "openai")
            .unwrap()["active_key_source"],
        "system"
    );

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "gemini",
                    "api_key": "gem-key-123"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "anthropic",
                    "base_url": "http://127.0.0.1:9999/v1"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/providers", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "ollama",
                    "base_url": "http://127.0.0.1:11434/v1"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, prov_body_2) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm/providers", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let provs_2: Vec<Value> = serde_json::from_slice(&prov_body_2).unwrap();
    assert_eq!(
        provs_2.iter().find(|p| p["provider_key"] == "openai").unwrap()["active_key_source"],
        "user"
    );
    assert_eq!(
        provs_2.iter().find(|p| p["provider_key"] == "gemini").unwrap()["active_key_source"],
        "user"
    );
    assert_eq!(
        provs_2.iter().find(|p| p["provider_key"] == "anthropic").unwrap()["active_key_source"],
        "none"
    );
    assert_eq!(
        provs_2.iter().find(|p| p["provider_key"] == "ollama").unwrap()["active_key_source"],
        "none"
    );

    let (status, _, _) = send(
        &app.router,
        authed("DELETE", "/api/v1/settings/llm/providers/openai", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, routing_empty_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm/routing", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&routing_empty_body).unwrap()["slots"],
        json!({})
    );

    let (status, _, _) = send(
        &app.router,
        authed("PUT", "/api/v1/settings/llm/routing", &member_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "slots": {
                        "chat": {
                            "primary": {
                                "provider_key": "openai",
                                "model": "gpt-4o",
                                "temperature": 0.2
                            },
                            "fallback": {
                                "provider_key": "anthropic",
                                "model": "claude-3-5-sonnet-20241022",
                                "temperature": 0.3
                            }
                        }
                    }
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);

    let (status, _, routing_body) = send(
        &app.router,
        authed("GET", "/api/v1/settings/llm/routing", &member_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let routing_val: Value = serde_json::from_slice(&routing_body).unwrap();
    assert_eq!(routing_val["slots"]["chat"]["primary"]["model"], "gpt-4o");

    for blocked_url in [
        "http://127.0.0.1:8080/v1",
        "http://10.0.0.1/v1",
        "http://169.254.169.254/v1",
        "http://100.64.0.1/v1",
        "http://192.0.2.1/v1",
        "http://198.51.100.1/v1",
        "http://203.0.113.1/v1",
        "http://240.0.0.1/v1",
        "http://[::1]/v1",
        "http://[fc00::1]/v1",
        "http://[fe80::1]/v1",
        "http://[::ffff:127.0.0.1]/v1",
        "http://ip6-localhost/v1",
        "http://ip6-allnodes/v1",
        "ftp://example.com/v1",
        "https://user:pass@example.com/v1",
        "https://example.com/v1?x=1",
        "https://example.com/v1#frag",
        "not-a-url",
    ] {
        let (status, _, _) = send(
            &app.router,
            authed("POST", "/api/v1/settings/llm/models", &member_token)
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({
                        "provider_key": "openai",
                        "base_url": blocked_url,
                        "api_key": "sk-test"
                    })
                    .to_string(),
                ))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::FORBIDDEN, "blocked_url={blocked_url}");
    }

    for provider_key in ["anthropic", "openai", "gemini", "custom"] {
        let (status, _, body) = send(
            &app.router,
            authed("POST", "/api/v1/settings/llm/models", &member_token)
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({
                        "provider_key": provider_key,
                        "base_url": "http://1.1.1.1/v1",
                        "api_key": "sk-test-token"
                    })
                    .to_string(),
                ))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let parsed: Value = serde_json::from_slice(&body).unwrap();
        assert!(parsed["data"].is_array());
    }

    for provider_key in ["openai", "openrouter", "anthropic", "other"] {
        let (status, _, body) = send(
            &app.router,
            authed("POST", "/api/v1/settings/llm/models", &member_token)
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({
                        "provider_key": provider_key
                    })
                    .to_string(),
                ))
                .unwrap(),
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        let parsed: Value = serde_json::from_slice(&body).unwrap();
        assert!(parsed["data"].is_array());
    }
}

#[tokio::test]
async fn disconnected_db_error_paths_coverage() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;
    let (_uid, token, _) = register_user(&app.router, "err@example.com", "ErrUser").await;

    let disconnected: Arc<surrealdb::Surreal<surrealdb::engine::remote::ws::Client>> =
        Arc::new(surrealdb::Surreal::init());

    let u_repo = SurrealUserRepository::new(disconnected.clone());
    let s_repo = SurrealAuthSessionRepository::new(disconnected.clone());
    let p_repo = SurrealOAuthProviderRepository::new(disconnected.clone());
    let i_repo = SurrealUserOAuthIdentityRepository::new(disconnected.clone());
    let f_repo = SurrealOAuthFlowRepository::new(disconnected.clone());
    let h_repo = SurrealAuthHandoffRepository::new(disconnected.clone());

    let uid = UserId::default();
    let sid = SessionId::default();
    let user = User::new(
        Email::new("disc@example.com").unwrap(),
        "Disc".into(),
        "hash".into(),
        UserRole::Member,
    )
    .unwrap();
    let session = AuthSession::new(uid.clone(), "h".into(), 60, None, None);

    assert!(u_repo.find_by_id(&uid).await.is_err());
    assert!(u_repo
        .find_by_email(&Email::new("disc@example.com").unwrap())
        .await
        .is_err());
    assert!(u_repo.save(&user).await.is_err());

    assert!(s_repo.find_by_id(&sid).await.is_err());
    assert!(s_repo.find_by_token_hash("h").await.is_err());
    assert!(s_repo.save(&session).await.is_err());
    assert!(s_repo.revoke(&sid).await.is_err());
    assert!(s_repo.revoke_all_for_user(&uid).await.is_err());
    assert!(s_repo.update_token_hash(&sid, "h2", Utc::now()).await.is_err());

    let pcfg = OAuthProviderConfig {
        provider_key: "google".into(),
        name: "Google".into(),
        provider_type: OAuthProviderType::Google,
        issuer: Some("https://accounts.google.com".into()),
        client_id: "c".into(),
        encrypted_client_secret: "e".into(),
        redirect_uri: "https://app.example.com/cb".into(),
        scopes: vec!["openid".into()],
        authorization_endpoint: None,
        token_endpoint: None,
        userinfo_endpoint: None,
        email_endpoint: None,
        jwks_uri: None,
        subject_claim: None,
        email_claim: None,
        name_claim: None,
        email_verified_claim: None,
        is_enabled: true,
        created_at: Utc::now(),
        updated_at: Utc::now(),
    };
    let ident = UserOAuthIdentity::new(uid.clone(), "google".into(), "sub".into(), None, false, None);
    let flow = OAuthFlowState::new(
        "google".into(),
        OAuthFlowPurpose::Login,
        None,
        "v".into(),
        None,
        "https://app.example.com/cb".into(),
        60,
    );
    let handoff = AuthHandoff::new(uid.clone(), "hc".into(), "ep".into(), 60);

    assert!(p_repo.find_by_key("google").await.is_err());
    assert!(p_repo.list_all().await.is_err());
    assert!(p_repo.list_enabled().await.is_err());
    assert!(p_repo.save(&pcfg).await.is_err());
    assert!(p_repo.delete("google").await.is_err());

    assert!(i_repo.find_by_provider_subject("google", "sub").await.is_err());
    assert!(i_repo.find_by_id(&ident.id).await.is_err());
    assert!(i_repo.list_for_user(&uid).await.is_err());
    assert!(i_repo.count_for_user(&uid).await.is_err());
    assert!(i_repo.save(&ident).await.is_err());
    assert!(i_repo.touch_last_login(&ident.id).await.is_err());
    assert!(i_repo.delete(&ident.id).await.is_err());

    assert!(f_repo.save(&flow).await.is_err());
    assert!(f_repo.consume(&flow.state).await.is_err());

    assert!(h_repo.save(&handoff).await.is_err());
    assert!(h_repo.consume_by_hash("hc").await.is_err());

    let mut broken_state = app.state.clone();
    broken_state.db = DatabasePool {
        client: disconnected,
    };
    let broken_router = create_router(broken_state);

    let (st, _, _) = send(
        &broken_router,
        Request::get("/api/v1/setup/status")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::INTERNAL_SERVER_ERROR);

    let (st, _, _) = send(
        &broken_router,
        Request::post("/api/v1/setup/initialize")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "admin_name": "Admin",
                    "admin_email": "a@b.example",
                    "admin_password": "Password123!"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::INTERNAL_SERVER_ERROR);

    for (method, uri, body_opt) in [
        ("GET", "/api/v1/candidate-profile", None),
        (
            "PUT",
            "/api/v1/candidate-profile",
            Some(json!({
                "phone": null,
                "location": "NYC",
                "linkedin_url": null,
                "github_url": null,
                "portfolio_url": null,
                "target_role": null,
                "required_keywords": [],
                "excluded_keywords": [],
                "target_locations": []
            })),
        ),
        ("GET", "/api/v1/settings/llm", None),
        (
            "PUT",
            "/api/v1/settings/llm",
            Some(json!({"provider": "openai", "api_key": "sk-12345678"})),
        ),
        ("DELETE", "/api/v1/settings/llm/openai", None),
        ("GET", "/api/v1/settings/llm/providers", None),
        (
            "PUT",
            "/api/v1/settings/llm/providers",
            Some(json!({"provider_key": "openai", "api_key": "sk-12345678"})),
        ),
        ("DELETE", "/api/v1/settings/llm/providers/openai", None),
        ("GET", "/api/v1/settings/llm/routing", None),
        (
            "PUT",
            "/api/v1/settings/llm/routing",
            Some(json!({"slots": {}})),
        ),
    ] {
        let req = match body_opt {
            Some(payload) => authed(method, uri, &token)
                .header("content-type", "application/json")
                .body(Body::from(payload.to_string()))
                .unwrap(),
            None => authed(method, uri, &token).body(Body::empty()).unwrap(),
        };
        let (st, _, _) = send(&broken_router, req).await;
        assert_eq!(st, StatusCode::INTERNAL_SERVER_ERROR, "{method} {uri}");
    }
}

#[tokio::test]
async fn oauth_repository_malformed_and_constraint_error_paths() {
    let app = build_test_app(vec!["127.0.0.1".into()], None, false).await;
    let p_repo = SurrealOAuthProviderRepository::new(app.db.client.clone());
    let i_repo = SurrealUserOAuthIdentityRepository::new(app.db.client.clone());
    let f_repo = SurrealOAuthFlowRepository::new(app.db.client.clone());
    let h_repo = SurrealAuthHandoffRepository::new(app.db.client.clone());

    app.db
        .client
        .query(
            "REMOVE TABLE oauth_provider;
             DEFINE TABLE oauth_provider SCHEMALESS;
             CREATE oauth_provider:bad_type SET provider_key = 'bad_type', provider_type = 'bogus';
             CREATE oauth_provider:missing_name SET provider_key = 'missing_name', provider_type = 'google';
             CREATE oauth_provider:bad_date SET provider_key = 'bad_date', provider_type = 'google',
                name = 'N', client_id = 'c', encrypted_client_secret = 'e', redirect_uri = 'https://a.example/cb',
                created_at = 'not-a-date', updated_at = 'not-a-date';
             REMOVE TABLE user_oauth_account;
             DEFINE TABLE user_oauth_account SCHEMALESS;
             CREATE user_oauth_account:no_uid SET provider_key = 'google', provider_user_id = 'sub1';
             REMOVE TABLE oauth_state;
             DEFINE TABLE oauth_state SCHEMALESS;
             CREATE oauth_state:bad_purpose SET state = 'st_bad_purpose', provider_key = 'google',
                purpose = 'bogus', code_verifier = 'v', redirect_uri = 'https://a.example/cb',
                expires_at = time::now() + 1h, used = false, created_at = time::now();
             REMOVE TABLE auth_handoff;
             DEFINE TABLE auth_handoff SCHEMALESS;
             CREATE auth_handoff:no_uid SET code = 'h_no_uid', encrypted_payload = 'p',
                expires_at = time::now() + 1h, used = false, created_at = time::now();",
        )
        .await
        .unwrap()
        .check()
        .unwrap();

    assert!(p_repo.find_by_key("bad_type").await.is_err());
    assert!(p_repo.find_by_key("missing_name").await.is_err());
    assert!(p_repo.find_by_key("bad_date").await.is_err());
    assert!(i_repo.find_by_id("no_uid").await.is_err());
    assert!(f_repo.consume("st_bad_purpose").await.is_err());
    assert!(h_repo.consume_by_hash("h_no_uid").await.is_err());

    let app2 = build_test_app(vec!["127.0.0.1".into()], None, false).await;
    let p_repo2 = SurrealOAuthProviderRepository::new(app2.db.client.clone());
    let i_repo2 = SurrealUserOAuthIdentityRepository::new(app2.db.client.clone());
    let f_repo2 = SurrealOAuthFlowRepository::new(app2.db.client.clone());
    let h_repo2 = SurrealAuthHandoffRepository::new(app2.db.client.clone());

    let uid = UserId::default();
    let ident = UserOAuthIdentity::new(
        uid.clone(),
        "google".into(),
        "sub-assert".into(),
        None,
        false,
        None,
    );
    i_repo2.save(&ident).await.unwrap();

    app2.db
        .client
        .query(
            "DEFINE FIELD OVERWRITE provider_key ON oauth_provider TYPE string ASSERT false;
             DEFINE FIELD OVERWRITE last_login_at ON user_oauth_account TYPE datetime ASSERT false;
             DEFINE FIELD OVERWRITE state ON oauth_state TYPE string ASSERT false;
             DEFINE FIELD OVERWRITE code ON auth_handoff TYPE string ASSERT false;",
        )
        .await
        .unwrap()
        .check()
        .unwrap();

    let pcfg = OAuthProviderConfig {
        provider_key: "google".into(),
        name: "Google".into(),
        provider_type: OAuthProviderType::Google,
        issuer: Some("https://accounts.google.com".into()),
        client_id: "c".into(),
        encrypted_client_secret: "e".into(),
        redirect_uri: "https://app.example.com/cb".into(),
        scopes: vec!["openid".into()],
        authorization_endpoint: None,
        token_endpoint: None,
        userinfo_endpoint: None,
        email_endpoint: None,
        jwks_uri: None,
        subject_claim: None,
        email_claim: None,
        name_claim: None,
        email_verified_claim: None,
        is_enabled: true,
        created_at: Utc::now(),
        updated_at: Utc::now(),
    };
    let flow = OAuthFlowState::new(
        "google".into(),
        OAuthFlowPurpose::Login,
        None,
        "v".into(),
        None,
        "https://app.example.com/cb".into(),
        60,
    );
    let handoff = AuthHandoff::new(uid, "hc2".into(), "ep".into(), 60);

    assert!(p_repo2.save(&pcfg).await.is_err());
    assert!(i_repo2.touch_last_login(&ident.id).await.is_err());
    assert!(f_repo2.save(&flow).await.is_err());
    assert!(h_repo2.save(&handoff).await.is_err());
}
