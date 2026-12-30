use axum::{extract::State, http::StatusCode, routing::get, Json, Router};
use serde::{Deserialize, Serialize};
use utoipa::ToSchema;
use validator::Validate;

use crate::{
    contexts::identity::domain::{User, UserRole},
    interfaces::http::workspaces::AppState,
    shared::error::AppError,
};

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct SetupStatusResponseDto {
    pub is_initialized: bool,
    pub has_admin: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, Validate, ToSchema)]
pub struct InitializeSetupRequestDto {
    #[validate(length(min = 1, message = "Admin name cannot be empty"))]
    pub admin_name: String,
    #[validate(email(message = "Invalid email format"))]
    pub admin_email: String,
    #[validate(length(min = 8, message = "Password must be at least 8 characters"))]
    pub admin_password: String,
    pub platform_llm_provider: Option<String>,
    pub platform_llm_api_key: Option<String>,
    pub platform_llm_base_url: Option<String>,
}

/// Builds the router for first-run platform setup endpoints.
///
/// # Arguments
/// * `state` - Application state shared with the status and initialize handlers.
///
/// # Returns
/// A router exposing `GET /api/v1/setup/status` and `POST /api/v1/setup/initialize`.
pub fn setup_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/setup/status", get(get_setup_status))
        .route(
            "/api/v1/setup/initialize",
            axum::routing::post(initialize_setup),
        )
        .with_state(state)
}

#[utoipa::path(
    get,
    path = "/api/v1/setup/status",
    responses(
        (status = 200, description = "Setup status", body = SetupStatusResponseDto)
    )
)]
/// Reports whether the platform has been initialized and whether at least one admin exists.
///
/// # Arguments
/// * `state` - Application state providing the SurrealDB client.
///
/// # Returns
/// JSON with `is_initialized` (the `system_config:initialized` flag, defaulting to false) and
/// `has_admin` derived from an admin user count.
///
/// # Errors
/// Returns a database error if either the config flag or admin count query fails.
pub async fn get_setup_status(
    State(state): State<AppState>,
) -> Result<Json<SetupStatusResponseDto>, AppError> {
    let db = &state.db.client;

    let mut cfg_res = db
        .query("SELECT * FROM `system_config` WHERE key = 'initialized';")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let cfg_rows: Vec<serde_json::Value> = cfg_res.take(0).unwrap_or_default();
    let is_initialized = cfg_rows
        .into_iter()
        .next()
        .and_then(|r| r.get("value").cloned())
        .and_then(|v| v.as_bool())
        .unwrap_or(false);

    let mut user_res = db
        .query("SELECT count() FROM user WHERE role = 'admin' GROUP ALL;")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let user_rows: Vec<serde_json::Value> = user_res.take(0).unwrap_or_default();
    let admin_count = user_rows
        .into_iter()
        .next()
        .and_then(|r| r.get("count").cloned())
        .and_then(|v| v.as_u64())
        .unwrap_or(0);

    Ok(Json(SetupStatusResponseDto {
        is_initialized,
        has_admin: admin_count > 0,
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/setup/initialize",
    request_body = InitializeSetupRequestDto,
    responses(
        (status = 201, description = "Platform initialized", body = serde_json::Value),
        (status = 409, description = "Already initialized"),
        (status = 400, description = "Validation error")
    )
)]
/// Performs one-time platform initialization by creating the first admin user and optionally a
/// platform-wide LLM provider.
///
/// Rejects the call once `system_config:initialized` is true, hashes the admin password with
/// Argon2, upserts the admin user, and, when both provider and API key are supplied, encrypts the
/// key and stores the provider. Finally marks the platform as initialized. This operation is not
/// transactional across steps.
///
/// # Arguments
/// * `state` - Application state providing the database and encryption key.
/// * `payload` - Validated admin credentials and optional default LLM provider settings.
///
/// # Returns
/// `201 Created` with the initialized status, admin user id, and admin email.
///
/// # Errors
/// Returns `Conflict` when already initialized, validation/domain errors for bad credentials, and
/// `Database`/`Internal` errors for persistence or encryption failures.
pub async fn initialize_setup(
    State(state): State<AppState>,
    Json(payload): Json<InitializeSetupRequestDto>,
) -> Result<(StatusCode, Json<serde_json::Value>), AppError> {
    payload
        .validate()
        .map_err(|e| AppError::Validation(e.to_string()))?;
    if payload.admin_name.trim().is_empty() {
        return Err(AppError::Validation("Admin name cannot be empty".into()));
    }

    let db = &state.db.client;

    let mut cfg_res = db
        .query("SELECT * FROM `system_config` WHERE key = 'initialized';")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let cfg_rows: Vec<serde_json::Value> = cfg_res.take(0).unwrap_or_default();
    let already_initialized = cfg_rows
        .into_iter()
        .next()
        .and_then(|r| r.get("value").cloned())
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    if already_initialized {
        return Err(AppError::Conflict(
            "Platform has already been initialized".into(),
        ));
    }

    // Atomically claim the initialization marker. `CREATE` fails on an existing
    // record id, so only one concurrent request can win the slot.
    let claim = db
        .query("CREATE type::record('system_config', 'initialized') SET key = 'initialized', value = false, is_secret = false, updated_at = time::now();")
        .await;
    match claim.and_then(|r| r.check()) {
        Ok(_) => {}
        Err(claim_err) => {
            let mut exists_res = db
                .query("SELECT * FROM `system_config` WHERE key = 'initialized' LIMIT 1;")
                .await
                .map_err(|e| AppError::Database(e.to_string()))?;
            let exists: Vec<serde_json::Value> = exists_res.take(0).unwrap_or_default();
            if exists.is_empty() {
                return Err(AppError::Database(format!(
                    "Failed to claim initialization: {claim_err}"
                )));
            }
            if exists[0].get("value").and_then(|v| v.as_bool()) != Some(false) {
                return Err(AppError::Conflict(
                    "Platform has already been initialized".into(),
                ));
            }

            let mut admin_res = db
                .query("SELECT VALUE id FROM `user` WHERE role = 'admin' LIMIT 1;")
                .await
                .map_err(|e| AppError::Database(e.to_string()))?;
            let admins: Vec<serde_json::Value> = admin_res.take(0).unwrap_or_default();
            if !admins.is_empty() {
                return Err(AppError::Conflict(
                    "Platform has already been initialized".into(),
                ));
            }

            // A previous initializer crashed after claiming but before finishing.
            // Allow takeover only after the claim has gone stale.
            let mut takeover_res = db
                .query(
                    "UPDATE type::record('system_config', 'initialized') SET updated_at = time::now() \
                     WHERE value = false AND updated_at < time::now() - 5m RETURN AFTER;",
                )
                .await
                .map_err(|e| AppError::Database(e.to_string()))?;
            let taken_over: Vec<serde_json::Value> = takeover_res.take(0).unwrap_or_default();
            if taken_over.is_empty() {
                return Err(AppError::Conflict(
                    "Platform initialization is already in progress".into(),
                ));
            }
        }
    }

    // Identify this attempt so a stale initializer can never delete or finalize
    // a claim taken over by another request.
    let mut token_res = db
        .query(
            "SELECT updated_at FROM ONLY type::record('system_config', 'initialized');",
        )
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let token_rows: Vec<serde_json::Value> = token_res.take(0).unwrap_or_default();
    let claim_token = token_rows
        .into_iter()
        .next()
        .and_then(|row| {
            row.get("updated_at")
                .and_then(|v| v.as_str())
                .map(str::to_string)
        })
        .ok_or_else(|| AppError::Database("Initialization claim lost".into()))?;

    let rollback_claim = || async {
        let _ = db
            .query(
                "DELETE type::record('system_config', 'initialized') \
                 WHERE value = false AND updated_at = type::datetime($claim_ts);",
            )
            .bind(("claim_ts", claim_token.clone()))
            .await;
    };

    // DNS validation only runs once this request owns the claim, so an
    // initialized platform never becomes an unauthenticated resolution oracle.
    let validated_base_url = match payload.platform_llm_base_url.as_deref() {
        Some(raw) if !raw.trim().is_empty() => {
            let trimmed = raw.trim();
            if let Err(err) = crate::shared::ssrf::resolve_and_verify_url(
                trimmed,
                false,
                &state.config.allowed_private_hosts,
            )
            .await
            {
                rollback_claim().await;
                return Err(err);
            }
            Some(trimmed.to_string())
        }
        _ => None,
    };

    // Domain validation can fail after the marker is claimed; roll the claim back
    // so a bad payload does not leave the platform looking mid-initialization.
    let admin_user = match (|| -> Result<User, AppError> {
        use crate::contexts::identity::domain::hasher::{Argon2PasswordHasher, PasswordHasher};
        let hasher = Argon2PasswordHasher::new();
        let password_hash = hasher.hash_password(&payload.admin_password)?;
        let email = crate::contexts::identity::domain::Email::new(&payload.admin_email)?;
        User::new(
            email,
            payload.admin_name.clone(),
            password_hash,
            UserRole::Admin,
        )
    })() {
        Ok(user) => user,
        Err(err) => {
            rollback_claim().await;
            return Err(err);
        }
    };
    let user_id = admin_user.id.0.clone();

    let insert_query = "
        UPSERT type::record('user', $id) SET
            name = $name,
            email = $email,
            password_hash = $password_hash,
            role = 'admin',
            totp_enabled = false,
            created_at = time::now(),
            updated_at = time::now();
    ";
    if let Err(err) = db
        .query(insert_query)
        .bind(("id", user_id.clone()))
        .bind(("name", admin_user.name))
        .bind(("email", admin_user.email))
        .bind(("password_hash", admin_user.password_hash))
        .await
        .and_then(|r| r.check())
    {
        rollback_claim().await;
        return Err(AppError::Database(format!(
            "Failed to save admin user: {err}"
        )));
    }

    let mut saved_provider: Option<String> = None;
    if let (Some(provider), Some(api_key)) = (
        &payload.platform_llm_provider,
        &payload.platform_llm_api_key,
    ) {
        if !provider.trim().is_empty() && !api_key.trim().is_empty() {
            let crypto =
                crate::shared::encryption::CryptoService::new(&state.config.encryption_key);
            let encrypted = match crypto.encrypt(api_key.trim()) {
                Ok(value) => value,
                Err(err) => {
                    rollback_claim().await;
                    let _ = db
                        .query("DELETE type::record('user', $id);")
                        .bind(("id", user_id.clone()))
                        .await;
                    return Err(AppError::Internal(err.to_string()));
                }
            };
            let prov_query = "
                UPSERT type::record('system_llm_provider', $provider) SET
                    provider_key = $provider,
                    name = $provider,
                    base_url = $base_url,
                    encrypted_api_key = $encrypted,
                    is_enabled = true,
                    allowed_models = [],
                    created_at = time::now(),
                    updated_at = time::now();
            ";
            if let Err(err) = db
                .query(prov_query)
                .bind(("provider", provider.trim().to_lowercase()))
                .bind(("base_url", validated_base_url.clone()))
                .bind(("encrypted", encrypted))
                .await
                .and_then(|r| r.check())
            {
                rollback_claim().await;
                let _ = db
                    .query("DELETE type::record('user', $id);")
                    .bind(("id", user_id.clone()))
                    .await;
                return Err(AppError::Database(format!(
                    "Failed to save platform provider: {err}"
                )));
            }
            saved_provider = Some(provider.trim().to_lowercase());
        }
    }

    let finalize = db
        .query(
            "UPDATE type::record('system_config', 'initialized') SET value = true, updated_at = time::now() \
             WHERE value = false AND updated_at = type::datetime($claim_ts) RETURN AFTER;",
        )
        .bind(("claim_ts", claim_token.clone()))
        .await;
    let finalized: Result<Vec<serde_json::Value>, String> = match finalize {
        Ok(mut results) => {
            let errors = results.take_errors();
            let rows: Vec<serde_json::Value> = results.take(0).unwrap_or_default();
            match errors.into_values().next() {
                Some(error) => Err(error.to_string()),
                None => Ok(rows),
            }
        }
        Err(error) => Err(error.to_string()),
    };
    if !matches!(&finalized, Ok(rows) if !rows.is_empty()) {
        let err = match &finalized {
            Ok(_) => "Initialization claim was taken over by another request".to_string(),
            Err(e) => e.to_string(),
        };
        rollback_claim().await;
        let _ = db
            .query("DELETE type::record('user', $id);")
            .bind(("id", user_id.clone()))
            .await;
        if let Some(provider_key) = saved_provider {
            let _ = db
                .query("DELETE type::record('system_llm_provider', $provider);")
                .bind(("provider", provider_key))
                .await;
        }
        return Err(AppError::Conflict(format!(
            "Failed to mark system initialized: {err}"
        )));
    }

    Ok((
        StatusCode::CREATED,
        Json(serde_json::json!({
            "status": "initialized",
            "admin_user_id": user_id,
            "admin_email": payload.admin_email
        })),
    ))
}
