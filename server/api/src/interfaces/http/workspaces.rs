pub mod auth_check;
pub mod event_handlers;
pub mod learning_handlers;
pub mod research_handlers;
pub mod role_handlers;

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::{get, post},
    Json, Router,
};
use serde::{de::DeserializeOwned, Deserialize};
use uuid::Uuid;

pub use auth_check::verify_workspace_owner;
pub use event_handlers::workspace_events;
pub use learning_handlers::{
    __path_toggle_learning_unit_completed, deepen_workspace_learning_unit,
    get_workspace_learning_session, list_tutor_provider_models, list_tutor_providers,
    toggle_learning_session_completed,
    get_workspace_knowledge, get_workspace_learning, get_workspace_learning_stats,
    get_workspace_learning_unit, get_workspace_match, get_workspace_question,
    get_workspace_question_stats, get_workspace_questions, toggle_learning_unit_completed,
    workspace_tutor_chat,
};
pub use research_handlers::{
    ask_workspace_knowledge_qa, get_workspace_claims, get_workspace_company, get_workspace_source,
    get_workspace_sources, KnowledgeQaRequestDto,
};
pub use role_handlers::{get_workspace_role, import_job_description_url, ImportJdUrlRequestDto};

use crate::{
    contexts::{
        identity::domain::UserId,
        workspace::{
            application::dtos::{
                CreateWorkspaceRequestDto, PatchWorkspaceObjectiveDto, WorkspacePageResponseDto,
                WorkspaceResponseDto, WorkspaceStatsDto,
            },
            domain::{WorkspaceId, WorkspaceStatus},
            infrastructure::db::DatabasePool,
        },
    },
    interfaces::grpc::{CreateRunPayload, GrpcClient, ResumePlanPayload},
    interfaces::http::{
        extractors::authenticated_user::AuthenticatedUser,
        pagination::{decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery},
        workflow_dtos::WorkflowRun,
    },
    shared::{config::AppConfig, error::AppError},
};

#[derive(Clone)]
pub struct AppState {
    pub db: DatabasePool,
    pub config: AppConfig,
    pub identity_service: std::sync::Arc<crate::contexts::identity::application::IdentityService>,
    pub oauth_service:
        Option<std::sync::Arc<crate::contexts::identity::application::oauth_service::OAuthService>>,
    pub workspace_service:
        std::sync::Arc<crate::contexts::workspace::application::WorkspaceService>,
    pub workflow_service: std::sync::Arc<crate::contexts::workflow::application::WorkflowService>,
    pub grpc_client: std::sync::Arc<GrpcClient>,
    pub storage:
        std::sync::Arc<crate::contexts::workspace::infrastructure::storage::ResumeObjectStore>,
    pub metrics: std::sync::Arc<crate::interfaces::http::metrics::MetricsCollector>,
}
#[derive(Debug, Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in = Query)]
pub struct WorkspaceListQuery {
    pub limit: Option<u32>,
    pub cursor: Option<String>,
    pub q: Option<String>,
    pub status: Option<WorkspaceStatus>,
}

/// Builds the router for all workspace endpoints, including nested role, research, learning, and
/// event routes.
///
/// # Arguments
/// * `state` - Application state shared with all workspace handlers.
///
/// # Returns
/// A router mounting the `/api/v1/workspaces/*` routes.
pub fn workspace_routes(state: AppState) -> Router {
    Router::new()
        .route(
            "/api/v1/workspaces",
            post(create_workspace).get(list_workspaces),
        )
        .route("/api/v1/workspaces/stats", get(get_workspace_stats))
        .route("/api/v1/workspaces/{id}", get(get_workspace))
        .route(
            "/api/v1/workspaces/{id}/objective",
            axum::routing::patch(update_workspace_objective),
        )
        .route("/api/v1/workspaces/{id}/events", get(workspace_events))
        .route("/api/v1/workspaces/{id}/match", get(get_workspace_match))
        .route("/api/v1/workspaces/{id}/role", get(get_workspace_role))
        .route(
            "/api/v1/workspaces/{id}/company",
            get(get_workspace_company),
        )
        .route(
            "/api/v1/workspaces/{id}/sources",
            get(get_workspace_sources),
        )
        .route(
            "/api/v1/workspaces/{id}/sources/{source_id}",
            get(get_workspace_source),
        )
        .route("/api/v1/workspaces/{id}/claims", get(get_workspace_claims))
        .route(
            "/api/v1/workspaces/{id}/qa",
            post(ask_workspace_knowledge_qa),
        )
        .route(
            "/api/v1/workspaces/{id}/import-jd",
            post(import_job_description_url),
        )
        .route(
            "/api/v1/workspaces/{id}/knowledge",
            get(get_workspace_knowledge),
        )
        .route(
            "/api/v1/workspaces/{id}/learning",
            get(get_workspace_learning),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/stats",
            get(get_workspace_learning_stats),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/{lesson_id}",
            get(get_workspace_learning_unit),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/{lesson_id}/toggle",
            axum::routing::put(toggle_learning_unit_completed),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}",
            get(get_workspace_learning_session),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}/toggle",
            axum::routing::put(toggle_learning_session_completed),
        )
        .route(
            "/api/v1/workspaces/{id}/learning/{lesson_id}/deepen",
            post(deepen_workspace_learning_unit),
        )
        .route(
            "/api/v1/workspaces/{id}/chat",
            post(workspace_tutor_chat),
        )
        .route(
            "/api/v1/llm/providers",
            get(list_tutor_providers),
        )
        .route(
            "/api/v1/llm/providers/{provider_key}/models",
            get(list_tutor_provider_models),
        )
        .route(
            "/api/v1/workspaces/{id}/questions",
            get(get_workspace_questions),
        )
        .route(
            "/api/v1/workspaces/{id}/questions/stats",
            get(get_workspace_question_stats),
        )
        .route(
            "/api/v1/workspaces/{id}/questions/{question_id}",
            get(get_workspace_question),
        )
        .with_state(state)
}

#[utoipa::path(
    post,
    path = "/api/v1/workspaces",
    request_body = CreateWorkspaceRequestDto,
    responses(
        (status = 201, description = "Workspace created", body = WorkspaceResponseDto),
        (status = 400, description = "Invalid payload")
    )
)]
/// Creates a workspace for the caller, optionally attaching a completed resume upload, resume text,
/// and job description, then kicks off the preparation workflow.
///
/// When `resume_upload_id` is supplied it must be a UUID owned by the caller with `completed`
/// status, and it cannot be combined with `resume_text`. Workspace, resume, and job-description
/// writes are committed in one transaction; transient write conflicts are retried up to three
/// times, and the upload is guarded by a compare-and-swap on `updated_at`. A failed workflow start
/// marks the workspace `failed` rather than failing the request.
///
/// # Arguments
/// * `state` - Application state providing services, database, and gRPC client.
/// * `auth_user` - Owner of the new workspace.
/// * `payload` - Validated workspace creation input.
///
/// # Returns
/// `201 Created` with the workspace response reflecting its initial pipeline state.
///
/// # Errors
/// Returns `Validation` for bad upload ids or conflicting resume inputs, `Forbidden` for an upload
/// not owned by the caller, `Conflict` for non-completed or concurrently modified uploads, and
/// database errors for failed transactions.
pub async fn create_workspace(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Json(payload): Json<CreateWorkspaceRequestDto>,
) -> std::result::Result<(StatusCode, Json<WorkspaceResponseDto>), AppError> {
    let user_id = auth_user.user_id;
    let clean_uid = user_id.0.replace("user:", "").replace('`', "");

    let mut validated_upload: Option<(String, String, serde_json::Value)> = None;

    if let Some(upload_id_raw) = &payload.resume_upload_id {
        let clean_upload_id = upload_id_raw.replace("resume_upload:", "").replace('`', "");
        if Uuid::parse_str(&clean_upload_id).is_err() {
            return Err(AppError::Validation(
                "Invalid resume_upload_id format".to_string(),
            ));
        }

        if let Some(text) = &payload.resume_text {
            if !text.trim().is_empty() {
                return Err(AppError::Validation(
                    "Cannot provide both resume_upload_id and resume_text simultaneously"
                        .to_string(),
                ));
            }
        }

        let db = &state.db.client;
        let mut upload_res = db
            .query("SELECT user_id, filename, object_key, status, updated_at FROM type::record('resume_upload', $upload_id);")
            .bind(("upload_id", clean_upload_id.clone()))
            .await
            .map_err(|e| AppError::Database(format!("Failed to lookup upload: {e}")))?;

        let rows: Vec<serde_json::Value> = upload_res.take(0).unwrap_or_default();
        let row = rows.into_iter().next().ok_or_else(|| {
            AppError::NotFound(format!("Resume upload {clean_upload_id} not found"))
        })?;

        let record_uid = match row.get("user_id") {
            Some(serde_json::Value::String(s)) => s.replace("user:", "").replace('`', ""),
            Some(serde_json::Value::Object(map)) => map
                .get("id")
                .and_then(|v| v.as_str())
                .unwrap_or_default()
                .replace("user:", "")
                .replace('`', ""),
            _ => String::new(),
        };

        if record_uid != clean_uid {
            return Err(AppError::Forbidden(
                "You do not own this resume upload".to_string(),
            ));
        }

        let status = row.get("status").and_then(|v| v.as_str()).unwrap_or("");
        if status != "completed" {
            return Err(AppError::Conflict(format!(
                "Resume upload status is '{status}', expected 'completed'"
            )));
        }

        let updated_at = row.get("updated_at").cloned().ok_or_else(|| {
            AppError::Conflict("Resume upload has no update timestamp".to_string())
        })?;

        let filename = row
            .get("filename")
            .and_then(|v| v.as_str())
            .unwrap_or("resume.pdf")
            .to_string();
        let object_key = row
            .get("object_key")
            .and_then(|v| v.as_str())
            .ok_or_else(|| AppError::Validation("Resume upload missing object_key".to_string()))?
            .to_string();

        validated_upload = Some((filename, object_key, updated_at));
    }

    let workspace = state
        .workspace_service
        .build_workspace(user_id.clone(), &payload)?;

    let db = &state.db.client;
    let ws_id = workspace.id.0.clone();

    let seniority_str = workspace.seniority.as_ref().map(|s| {
        serde_json::to_value(s)
            .unwrap_or_default()
            .as_str()
            .unwrap_or("")
            .to_string()
    });

    let mut statements = vec!["BEGIN TRANSACTION;".to_string()];

    if payload.resume_upload_id.is_some() {
        statements.push(
            "LET $updated_uploads = (UPDATE type::record('resume_upload', $upload_id) SET
                updated_at = time::now()
             WHERE user_id = type::record('user', $user_id)
               AND status = 'completed'
               AND object_key = $source_object_key
               AND updated_at = type::datetime($source_updated_at));
             IF array::len($updated_uploads) != 1 THEN
                 THROW 'Resume upload CAS conflict: upload is no longer owned, completed, or unchanged';
             END;".to_string(),
        );
    }

    statements.push(
        "UPSERT type::record('workspace', $ws_id) SET
            user_id = type::record('user', $user_id),
            company_name = $company_name,
            role_title = $role_title,
            status = $status,
            current_phase = $current_phase,
            progress_percent = $progress_percent,
            seniority = $seniority,
            target_date = $target_date,
            prep_time_weeks = $prep_time_weeks,
            user_prompt = $user_prompt,
            current_objective = $current_objective,
            workflow_mode = $workflow_mode,
            company_urls = $company_urls,
            created_at = type::datetime($created_at),
            updated_at = type::datetime($updated_at);"
            .to_string(),
    );

    if payload.resume_upload_id.is_some() {
        statements.push(
            "UPSERT type::record('resume', $res_id) SET
                workspace_id = type::record('workspace', $ws_id),
                raw_text = '',
                source_upload_id = type::record('resume_upload', $upload_id),
                source_object_key = $source_object_key,
                source_filename = $source_filename,
                parsed_skills = [],
                experience = [],
                education = [],
                created_at = time::now();"
                .to_string(),
        );
    } else if payload.resume_text.is_some() {
        statements.push(
            "UPSERT type::record('resume', $res_id) SET
                workspace_id = type::record('workspace', $ws_id),
                raw_text = $raw_text,
                parsed_skills = [],
                experience = [],
                education = [],
                created_at = time::now();"
                .to_string(),
        );
    }

    if payload.job_description.is_some() || payload.jd_url.is_some() {
        statements.push(
            "UPSERT type::record('job_description', $jd_id) SET
                workspace_id = type::record('workspace', $ws_id),
                raw_text = $jd_raw_text,
                jd_url = $jd_url,
                requirements = [];"
                .to_string(),
        );
    }

    statements.push("COMMIT TRANSACTION;".to_string());

    let tx_sql = statements.join("\n");

    let mut committed = false;
    for attempt in 0..=3 {
        let mut query_builder = db
            .query(&tx_sql)
            .bind(("ws_id", ws_id.clone()))
            .bind(("user_id", clean_uid.clone()))
            .bind(("company_name", workspace.company_name.clone()))
            .bind(("role_title", workspace.role_title.clone()))
            .bind(("status", "pending"))
            .bind(("current_phase", "preparing_input"))
            .bind(("progress_percent", 0i64))
            .bind(("seniority", seniority_str.clone()))
            .bind(("target_date", workspace.target_date))
            .bind((
                "prep_time_weeks",
                workspace.prep_time_weeks.map(|w| w as i64),
            ))
            .bind(("user_prompt", workspace.user_prompt.clone()))
            .bind(("current_objective", workspace.current_objective.clone()))
            .bind(("workflow_mode", workspace.workflow_mode.clone()))
            .bind(("company_urls", payload.company_urls.clone()))
            .bind(("created_at", workspace.created_at.to_rfc3339()))
            .bind(("updated_at", workspace.updated_at.to_rfc3339()))
            .bind(("res_id", format!("res_{ws_id}")))
            .bind(("jd_id", format!("jd_{ws_id}")))
            .bind(("raw_text", payload.resume_text.clone().unwrap_or_default()))
            .bind((
                "jd_raw_text",
                payload.job_description.clone().unwrap_or_default(),
            ))
            .bind(("jd_url", payload.jd_url.clone()));

        if let Some(upload_id_raw) = &payload.resume_upload_id {
            let clean_upload_id = upload_id_raw.replace("resume_upload:", "").replace('`', "");
            let (upload_filename, upload_object_key, upload_updated_at) =
                validated_upload.as_ref().unwrap();
            query_builder = query_builder
                .bind(("upload_id", clean_upload_id))
                .bind(("source_filename", upload_filename.clone()))
                .bind(("source_object_key", upload_object_key.clone()))
                .bind(("source_updated_at", upload_updated_at.clone()));
        }

        let mut tx_res = match query_builder.await {
            Ok(result) => result,
            Err(error) if attempt < 3 && is_transient_write_conflict(&error.to_string()) => {
                continue;
            }
            Err(error) => {
                return Err(AppError::Database(format!(
                    "Transaction execution failed: {error}"
                )));
            }
        };

        let errors = tx_res.take_errors();
        if !errors.is_empty() {
            let error_msg = format!("{:?}", errors);
            if attempt < 3 && is_transient_write_conflict(&error_msg) {
                continue;
            }
            if error_msg.contains("Resume upload CAS conflict") {
                return Err(AppError::Conflict(
                    "Failed to use resume upload: upload is no longer owned, completed, or unchanged"
                        .to_string(),
                ));
            }
            return Err(AppError::Database(format!(
                "Workspace creation transaction failed: {error_msg}"
            )));
        }
        committed = true;
        break;
    }

    if !committed {
        return Err(AppError::Database(
            "Workspace transaction exhausted transient conflict retries".to_string(),
        ));
    }

    let mut status = workspace.status;
    let mut current_phase = workspace.current_phase;

    let workflow_id = if workspace.workflow_mode == "static" {
        "interview-preparation-static".to_string()
    } else if workspace.workflow_mode == "dynamic" {
        "interview-preparation-dynamic".to_string()
    } else {
        "interview-preparation-hybrid".to_string()
    };

    match start_workspace_run(&state, &user_id, &ws_id, workflow_id, Some(&ws_id)).await {
        Ok(run) => {
            tracing::info!(workspace_id = %ws_id, run_id = %run.id, "triggered intelligence workflow run");
        }
        Err(e) => {
            tracing::error!(
                workspace_id = %ws_id,
                error = %e,
                "Failed to trigger intelligence workflow run; marking workspace failed"
            );
            if let Err(e) = state
                .workspace_service
                .update_progress(
                    &workspace.id,
                    crate::contexts::workspace::domain::PipelinePhase::Failed,
                    0,
                )
                .await
            {
                tracing::error!(workspace_id = %ws_id, error = %e, "failed to mark workspace failed");
            }
            status = crate::contexts::workspace::domain::WorkspaceStatus::Failed;
            current_phase = crate::contexts::workspace::domain::PipelinePhase::Failed;
        }
    }

    let response = WorkspaceResponseDto {
        id: workspace.id.0,
        user_id: user_id.0,
        company_name: workspace.company_name,
        role_title: workspace.role_title,
        status,
        current_phase,
        progress_percent: if status == crate::contexts::workspace::domain::WorkspaceStatus::Failed {
            0
        } else {
            workspace.progress_percent
        },
        seniority: workspace.seniority,
        user_prompt: workspace.user_prompt,
        current_objective: workspace.current_objective,
        workflow_mode: Some(workspace.workflow_mode),
        created_at: workspace.created_at,
        updated_at: chrono::Utc::now(),
    };
    Ok((StatusCode::CREATED, Json(response)))
}

#[derive(Deserialize)]
struct StoredWorkspace {
    company_name: String,
    role_title: String,
    seniority: Option<String>,
    company_urls: Option<Vec<String>>,
    user_prompt: Option<String>,
    workflow_mode: Option<String>,
}
#[derive(Default, Deserialize)]
struct StoredResume {
    raw_text: Option<String>,
    source_upload_id: Option<serde_json::Value>,
    source_filename: Option<String>,
}

#[derive(Default, Deserialize)]
struct StoredJobDescription {
    raw_text: Option<String>,
    jd_url: Option<String>,
}

/// Deserializes an optional JSON row into a typed value, mapping malformed data to a database error.
///
/// # Arguments
/// * `row` - Optional JSON row returned by a query.
///
/// # Returns
/// `None` for a missing row, or the deserialized value.
///
/// # Errors
/// Returns a database error when the row does not match the target type.
fn parse_stored<T: DeserializeOwned>(
    row: Option<serde_json::Value>,
) -> std::result::Result<Option<T>, AppError> {
    row.map(|v| {
        serde_json::from_value(v)
            .map_err(|e| AppError::Database(format!("Malformed stored workspace input: {e}")))
    })
    .transpose()
}

/// Loads a workspace's stored inputs and submits an interview-preparation run to the intelligence
/// service.
///
/// Missing resume and job-description rows are tolerated (their fields default to empty), while a
/// missing workspace is an error. The caller's resolved LLM configuration is included and an
/// optional idempotency key is forwarded to the gRPC call.
///
/// # Arguments
/// * `state` - Application state providing the database and gRPC client.
/// * `user_id` - User the run is created for and whose LLM config is resolved.
/// * `workspace_id` - Workspace whose stored inputs are used.
/// * `workflow_id` - Intelligence workflow to run.
/// * `idempotency_key` - Optional key deduplicating repeated run creation.
///
/// # Returns
/// The created workflow run returned by the intelligence service.
///
/// # Errors
/// Returns `NotFound` when the workspace is missing and database/gRPC errors for query,
/// deserialization, config-resolution, or run-creation failures.
pub(crate) async fn start_workspace_run(
    state: &AppState,
    user_id: &UserId,
    workspace_id: &str,
    workflow_id: String,
    idempotency_key: Option<&str>,
) -> std::result::Result<WorkflowRun, AppError> {
    let mut res = state
        .db
        .client
        .query(
            "SELECT company_name, role_title, seniority, company_urls, user_prompt, workflow_mode FROM type::record('workspace', $ws_id);
             SELECT raw_text, source_upload_id, source_filename FROM type::record('resume', $res_id);
             SELECT raw_text, jd_url FROM type::record('job_description', $jd_id);",
        )
        .bind(("ws_id", workspace_id.to_string()))
        .bind(("res_id", format!("res_{workspace_id}")))
        .bind(("jd_id", format!("jd_{workspace_id}")))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let workspace: StoredWorkspace =
        parse_stored(res.take(0).map_err(|e| AppError::Database(e.to_string()))?)?
            .ok_or_else(|| AppError::NotFound(format!("Workspace {workspace_id} not found")))?;
    let resume: StoredResume =
        parse_stored(res.take(1).map_err(|e| AppError::Database(e.to_string()))?)?
            .unwrap_or_default();
    let jd: StoredJobDescription =
        parse_stored(res.take(2).map_err(|e| AppError::Database(e.to_string()))?)?
            .unwrap_or_default();

    let resume_upload_id = resume.source_upload_id.and_then(|val| match val {
        serde_json::Value::String(s) => Some(s.replace("resume_upload:", "").replace('`', "")),
        serde_json::Value::Object(map) => map
            .get("id")
            .and_then(|v| v.as_str())
            .map(|s| s.replace("resume_upload:", "").replace('`', "")),
        _ => None,
    });

    let payload = CreateRunPayload {
        workspace_id: workspace_id.to_string(),
        user_id: user_id.0.clone(),
        workflow_id,
        company_name: workspace.company_name,
        role_title: workspace.role_title,
        company_urls: workspace.company_urls.unwrap_or_default(),
        resume_text: resume.raw_text.unwrap_or_default(),
        resume_upload_id,
        resume_filename: resume.source_filename,
        job_description: jd.raw_text.unwrap_or_default(),
        jd_url: jd.jd_url,
        seniority: workspace.seniority,
        user_prompt: workspace.user_prompt,
        workflow_mode: workspace.workflow_mode,
        llm_config: resolve_llm_config(state, user_id).await?,
    };
    state
        .grpc_client
        .create_run(&payload, idempotency_key)
        .await
}
/// Builds the LLM configuration payload for a user from stored provider and routing records.
///
/// Decrypts both user-owned and enabled platform provider keys; a key that fails to decrypt is
/// substituted with an empty string rather than failing the request. Returns `Some` even when no
/// providers exist, producing empty maps for the intelligence service.
///
/// # Arguments
/// * `state` - Application state providing the database and encryption key.
/// * `user_id` - User whose providers and model routing are loaded.
///
/// # Returns
/// JSON with `user_providers`, `system_providers`, and `model_routing` (defaulting to `{}`).
///
/// # Errors
/// Returns a database error when any provider or routing query fails.
pub(crate) async fn resolve_llm_config(
    state: &AppState,
    user_id: &crate::contexts::identity::domain::UserId,
) -> std::result::Result<Option<serde_json::Value>, AppError> {
    let db = &state.db.client;
    let crypto = crate::shared::encryption::CryptoService::new(&state.config.encryption_key);

    let mut user_prov_res = db
        .query("SELECT * FROM user_llm_provider WHERE user_id = type::record('user', $uid);")
        .bind(("uid", user_id.0.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let user_providers: Vec<serde_json::Value> = user_prov_res.take(0).unwrap_or_default();

    let mut sys_prov_res = db
        .query("SELECT * FROM system_llm_provider WHERE is_enabled = true;")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let system_providers: Vec<serde_json::Value> = sys_prov_res.take(0).unwrap_or_default();

    let mut routing_res = db
        .query("SELECT slots FROM type::record('user_model_routing', $uid);")
        .bind(("uid", user_id.0.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let routing_rows: Vec<serde_json::Value> = routing_res.take(0).unwrap_or_default();
    let user_slots = routing_rows
        .into_iter()
        .next()
        .and_then(|r| r.get("slots").cloned())
        .unwrap_or(serde_json::json!({}));

    let mut decrypted_user_providers = serde_json::Map::new();
    for up in user_providers {
        if let Some(pkey) = up.get("provider_key").and_then(|v| v.as_str()) {
            let key = up
                .get("encrypted_api_key")
                .and_then(|v| v.as_str())
                .map(|k| crypto.decrypt(k).unwrap_or_default())
                .unwrap_or_default();
            decrypted_user_providers.insert(
                pkey.to_string(),
                serde_json::json!({
                    "provider_key": pkey,
                    "api_key": key,
                    "base_url": up.get("base_url").cloned()
                }),
            );
        }
    }

    let mut decrypted_system_providers = serde_json::Map::new();
    for sp in system_providers {
        if let Some(pkey) = sp.get("provider_key").and_then(|v| v.as_str()) {
            let key = sp
                .get("encrypted_api_key")
                .and_then(|v| v.as_str())
                .map(|k| crypto.decrypt(k).unwrap_or_default())
                .unwrap_or_default();
            decrypted_system_providers.insert(
                pkey.to_string(),
                serde_json::json!({
                    "provider_key": pkey,
                    "name": sp.get("name").cloned(),
                    "api_key": key,
                    "base_url": sp.get("base_url").cloned(),
                    "allowed_models": sp.get("allowed_models").cloned()
                }),
            );
        }
    }

    Ok(Some(serde_json::json!({
        "user_providers": decrypted_user_providers,
        "system_providers": decrypted_system_providers,
        "model_routing": user_slots,
    })))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/stats",
    responses((status = 200, body = WorkspaceStatsDto))
)]
/// Returns aggregate pipeline statistics for the authenticated user's workspaces.
///
/// # Arguments
/// * `state` - Application state providing the workspace service.
/// * `auth_user` - User whose workspace stats are computed.
///
/// # Returns
/// JSON workspace statistics for that user.
///
/// # Errors
/// Propagates workspace-service query errors.
pub async fn get_workspace_stats(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> std::result::Result<Json<WorkspaceStatsDto>, AppError> {
    let stats = state
        .workspace_service
        .workspace_stats(&auth_user.user_id)
        .await?;
    Ok(Json(stats))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces",
    params(WorkspaceListQuery),
    responses((status = 200, description = "List workspaces", body = WorkspacePageResponseDto))
)]
/// Lists the caller's workspaces with optional status filter, search, and cursor pagination.
///
/// The cursor is bound to the user's scope and a fingerprint of the search term and status, and is
/// re-encoded from the last returned row when more results exist. Ordering and the exact page
/// semantics are delegated to the workspace service.
///
/// # Arguments
/// * `state` - Application state providing the workspace service and signing secret.
/// * `auth_user` - Owner whose workspaces are listed.
/// * `query` - Page size, optional cursor, search text, and optional status filter.
///
/// # Returns
/// A page of workspace responses, optional next cursor, and total matching count.
///
/// # Errors
/// Returns validation errors for bad limits/q/cursors and propagates workspace-service errors.
pub async fn list_workspaces(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<WorkspaceListQuery>,
) -> std::result::Result<Json<WorkspacePageResponseDto>, AppError> {
    let user_id = auth_user.user_id;
    let page_query = PageQuery {
        limit: query.limit,
        cursor: query.cursor,
        q: query.q,
    };
    let limit = page_query.limit()?;
    let search = page_query.normalized_q()?;
    let status = query.status.map(|value| match value {
        WorkspaceStatus::Pending => "pending",
        WorkspaceStatus::Processing => "processing",
        WorkspaceStatus::Ready => "ready",
        WorkspaceStatus::Failed => "failed",
    });
    let filter_sha256 = filter_fingerprint(&serde_json::json!({"q": search, "status": status}));
    let scope = format!("user:{}", user_id.0);
    let decoded_cursor = page_query
        .cursor
        .as_deref()
        .map(|token| {
            decode_cursor(
                token,
                state.config.jwt_secret.as_bytes(),
                "workspace",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let raw_cursor = decoded_cursor.as_ref().map(|cursor| cursor.id.as_str());
    let cursor_timestamp = decoded_cursor
        .as_ref()
        .map(|cursor| cursor.timestamp.as_str());
    let (workspaces, raw_next_cursor, total_count) = state
        .workspace_service
        .list_workspaces(
            &user_id,
            raw_cursor,
            cursor_timestamp,
            limit,
            search.as_deref(),
            status,
        )
        .await?;

    let next_cursor = if raw_next_cursor.is_some() {
        workspaces
            .last()
            .map(|last| {
                encode_cursor(
                    &PageCursor {
                        table: "workspace".into(),
                        scope,
                        filter_sha256,
                        timestamp: last.created_at.to_rfc3339(),
                        id: last.id.0.clone(),
                    },
                    state.config.jwt_secret.as_bytes(),
                )
            })
            .transpose()?
    } else {
        None
    };
    let items = workspaces
        .into_iter()
        .map(|w| WorkspaceResponseDto {
            id: w.id.0,
            user_id: w.user_id.0,
            company_name: w.company_name,
            role_title: w.role_title,
            status: w.status,
            current_phase: w.current_phase,
            progress_percent: w.progress_percent,
            seniority: w.seniority,
            user_prompt: w.user_prompt,
            current_objective: w.current_objective,
            workflow_mode: Some(w.workflow_mode),
            created_at: w.created_at,
            updated_at: w.updated_at,
        })
        .collect();
    Ok(Json(WorkspacePageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}",
    responses(
        (status = 200, description = "Workspace details", body = WorkspaceResponseDto),
        (status = 404, description = "Workspace not found")
    )
)]
/// Returns a single workspace owned by the caller.
///
/// # Arguments
/// * `state` - Application state providing the workspace service.
/// * `auth_user` - Owner expected to match the workspace.
/// * `id` - Workspace id, optionally `workspace:`-prefixed.
///
/// # Returns
/// JSON with the workspace's current pipeline details.
///
/// # Errors
/// Returns `NotFound` (or authorization errors) from the workspace service when the workspace is
/// missing or not owned by the caller.
pub async fn get_workspace(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Json<WorkspaceResponseDto>, AppError> {
    let clean_id = id.replace("workspace:", "").replace('`', "");
    let w = state
        .workspace_service
        .get_workspace(&WorkspaceId(clean_id.clone()), &auth_user.user_id)
        .await?;

    Ok(Json(WorkspaceResponseDto {
        id: w.id.0,
        user_id: w.user_id.0,
        company_name: w.company_name,
        role_title: w.role_title,
        status: w.status,
        current_phase: w.current_phase,
        progress_percent: w.progress_percent,
        seniority: w.seniority,
        user_prompt: w.user_prompt,
        current_objective: w.current_objective,
        workflow_mode: Some(w.workflow_mode),
        created_at: w.created_at,
        updated_at: w.updated_at,
    }))
}
#[utoipa::path(
    patch,
    path = "/api/v1/workspaces/{id}/objective",
    request_body = PatchWorkspaceObjectiveDto,
    responses(
        (status = 200, description = "Workspace objective updated and resume-plan triggered", body = serde_json::Value),
        (status = 404, description = "Workspace not found")
    )
)]
/// Updates a workspace's current objective and asks the latest workflow run to resume preparation.
///
/// The ownership check runs first. If a latest run exists, a resume-plan request is sent; failures
/// there are logged and do not fail the HTTP request.
///
/// # Arguments
/// * `state` - Application state providing the workspace service, database, and gRPC client.
/// * `auth_user` - Owner expected to match the workspace.
/// * `id` - Workspace id, optionally `workspace:`-prefixed.
/// * `payload` - New objective prompt.
///
/// # Returns
/// JSON confirming the workspace id, new objective, and `updated` status.
///
/// # Errors
/// Returns ownership/not-found errors before any write, and a database error if the objective
/// update fails.
pub async fn update_workspace_objective(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Json(payload): Json<crate::contexts::workspace::application::dtos::PatchWorkspaceObjectiveDto>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_id = id.replace("workspace:", "").replace('`', "");
    let _ = state
        .workspace_service
        .get_workspace(&WorkspaceId(clean_id.clone()), &auth_user.user_id)
        .await?;

    let db = &state.db.client;
    db.query("UPDATE type::record('workspace', $ws_id) SET current_objective = $prompt, updated_at = time::now();")
        .bind(("ws_id", clean_id.clone()))
        .bind(("prompt", payload.prompt.clone()))
        .await
        .and_then(|res| res.check())
        .map_err(|e| AppError::Database(format!("Failed to update objective: {e}")))?;

    let mut run_res = db
        .query("SELECT id, created_at FROM workflow_run WHERE workspace_id = type::record('workspace', $ws_id) ORDER BY created_at DESC LIMIT 1;")
        .bind(("ws_id", clean_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let latest_run_rows: Vec<serde_json::Value> = run_res.take(0).unwrap_or_default();
    let latest_run = latest_run_rows.into_iter().next();

    if let Some(run_val) = latest_run {
        let run_id = run_val["id"]
            .as_str()
            .unwrap_or_default()
            .replace("workflow_run:", "")
            .replace('`', "");

        let resume_payload = ResumePlanPayload {
            prompt: payload.prompt.clone(),
            llm_config: resolve_llm_config(&state, &auth_user.user_id).await?,
        };

        let _ = state
            .grpc_client
            .resume_plan(&run_id, &resume_payload)
            .await
            .map_err(|e| {
                tracing::warn!(run_id = %run_id, error = %e, "resume_plan call error");
                e
            });
    }

    Ok(Json(serde_json::json!({
        "workspace_id": clean_id,
        "current_objective": payload.prompt,
        "status": "updated"
    })))
}

impl IntoResponse for AppError {
    /// Maps an application error to an HTTP status and JSON error body, hiding database/internal
    /// details from clients while logging them server-side.
    ///
    /// # Returns
    /// An HTTP response with `{"error":{"message":..., "status_code":...}}`; database and internal
    /// failures always return a generic message with status 500.
    fn into_response(self) -> Response {
        let (status, error_message) = match self {
            AppError::NotFound(msg) => (StatusCode::NOT_FOUND, msg),
            AppError::Validation(msg) => (StatusCode::BAD_REQUEST, msg),
            AppError::Unauthorized(msg) => (StatusCode::UNAUTHORIZED, msg),
            AppError::Forbidden(msg) => (StatusCode::FORBIDDEN, msg),
            AppError::Conflict(msg) => (StatusCode::CONFLICT, msg),
            AppError::Database(detail) => {
                tracing::error!(error = %detail, "Database error while handling request");
                (
                    StatusCode::INTERNAL_SERVER_ERROR,
                    "An internal server error occurred".to_owned(),
                )
            }
            AppError::ExternalService(msg) => (StatusCode::BAD_GATEWAY, msg),
            AppError::ServiceUnavailable(msg) => (StatusCode::SERVICE_UNAVAILABLE, msg),
            AppError::Internal(detail) => {
                tracing::error!(error = %detail, "Internal error while handling request");
                (
                    StatusCode::INTERNAL_SERVER_ERROR,
                    "An internal server error occurred".to_owned(),
                )
            }
        };

        let body = Json(serde_json::json!({
            "error": {
                "message": error_message,
                "status_code": status.as_u16(),
            }
        }));

        (status, body).into_response()
    }
}
/// Reports whether a database error message indicates a retryable write conflict.
///
/// Matches case-insensitively on "transaction conflict", "write conflict", and "serialization
/// failure".
///
/// # Arguments
/// * `message` - Error text from a database operation.
///
/// # Returns
/// `true` when the failure is a transient conflict worth retrying.
fn is_transient_write_conflict(message: &str) -> bool {
    let message = message.to_ascii_lowercase();
    message.contains("transaction conflict")
        || message.contains("write conflict")
        || message.contains("serialization failure")
}

#[cfg(test)]
mod retry_tests {
    use super::*;

    /// Confirms only transient conflict markers are treated as retryable while other failures and
    /// the resume-upload CAS conflict are not.
    #[test]
    fn only_transient_write_conflicts_are_retryable() {
        assert!(is_transient_write_conflict("Transaction conflict detected"));
        assert!(is_transient_write_conflict("write conflict during commit"));
        assert!(is_transient_write_conflict("serialization failure"));
        assert!(!is_transient_write_conflict("Resume upload CAS conflict"));
        assert!(!is_transient_write_conflict("permission denied"));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Verifies database and internal errors return a generic 500 body without leaking details.
    #[tokio::test]
    async fn database_and_internal_errors_return_generic_server_error() {
        let sentinel = "sensitive-error-detail-7d91";
        let cases = [
            AppError::Database(sentinel.to_owned()),
            AppError::Internal(sentinel.to_owned()),
        ];

        for error in cases {
            let response = error.into_response();
            assert_eq!(response.status(), StatusCode::INTERNAL_SERVER_ERROR);

            let body = axum::body::to_bytes(response.into_body(), usize::MAX)
                .await
                .expect("response body should be readable");
            let body_text =
                String::from_utf8(body.to_vec()).expect("response body should be UTF-8");
            assert!(!body_text.contains(sentinel));
            let body_json: serde_json::Value =
                serde_json::from_str(&body_text).expect("response body should be JSON");
            assert_eq!(
                body_json["error"]["message"],
                "An internal server error occurred"
            );
        }
    }
}
