use std::{convert::Infallible, time::Duration};

use axum::{
    extract::{Path, Query, State},
    http::HeaderMap,
    response::sse::{Event, KeepAlive, Sse},
    routing::get,
    Json, Router,
};
use tokio_stream::Stream;

use crate::{
    interfaces::http::{
        extractors::authenticated_user::AuthenticatedUser,
        pagination::{decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery},
        workspaces::AppState,
    },
    shared::error::AppError,
};

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct AdminProviderDto {
    pub provider_key: String,
    pub name: String,
    pub base_url: Option<String>,
    pub encrypted_api_key: Option<String>,
    pub is_enabled: bool,
    pub allowed_models: Vec<String>,
    pub has_key: bool,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct UpsertAdminProviderRequestDto {
    pub provider_key: String,
    pub name: Option<String>,
    pub base_url: Option<String>,
    pub api_key: Option<String>,
    pub is_enabled: Option<bool>,
    pub allowed_models: Option<Vec<String>>,
}
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct AdminPipelineItemDto {
    pub workspace_id: String,
    pub company_name: String,
    pub role_title: String,
    pub status: String,
    pub current_phase: String,
    pub progress_percent: u64,
    pub created_at: String,
    pub execution: Option<serde_json::Value>,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct AdminPipelineListResponseDto {
    pub pipelines: Vec<AdminPipelineItemDto>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct AdminPipelineLogsResponseDto {
    pub workspace_id: String,
    pub logs: Vec<serde_json::Value>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}

/// Builds the router for administrator-only pipeline, provider, and settings endpoints.
///
/// # Arguments
/// * `state` - Application state shared with all admin handlers.
///
/// # Returns
/// A router mounting the `/api/v1/admin/*` routes.
pub fn admin_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/admin/pipelines", get(list_pipelines))
        .route(
            "/api/v1/admin/pipelines/{workspace_id}",
            get(get_pipeline_detail),
        )
        .route(
            "/api/v1/admin/pipelines/{workspace_id}/logs",
            get(get_pipeline_logs),
        )
        .route(
            "/api/v1/admin/pipelines/{workspace_id}/events",
            get(stream_pipeline_events),
        )
        .route(
            "/api/v1/admin/providers",
            get(list_admin_providers).post(upsert_admin_provider),
        )
        .route(
            "/api/v1/admin/providers/{provider_key}",
            axum::routing::put(upsert_admin_provider),
        )
        .route(
            "/api/v1/admin/settings",
            get(get_admin_settings).put(update_admin_settings),
        )
        .route("/api/v1/admin/users", get(list_admin_users))
        .route(
            "/api/v1/admin/users/{user_id}",
            axum::routing::patch(update_admin_user),
        )
        .with_state(state)
}

/// Confirms the user's persisted role is `admin`, guarding administrative endpoints.
///
/// Missing users or missing role fields are treated as non-admin.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `user_id` - User id whose role is checked.
///
/// # Returns
/// `Ok(())` when the user is an administrator.
///
/// # Errors
/// Returns `Forbidden` for non-admins and a database error when the role query fails.
pub(crate) async fn verify_admin(state: &AppState, user_id: &str) -> Result<(), AppError> {
    let db = &state.db.client;
    let mut res = db
        .query("SELECT role FROM type::record('user', $uid);")
        .bind(("uid", user_id.to_string()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;

    let row: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let role = row
        .as_ref()
        .and_then(|r| r.get("role"))
        .and_then(|v| v.as_str())
        .unwrap_or("member");

    if role != "admin" {
        return Err(AppError::Forbidden(
            "Administrator privileges required".into(),
        ));
    }
    Ok(())
}

#[utoipa::path(
    get,
    path = "/api/v1/admin/pipelines",
    params(PageQuery),
    responses((status = 200, body = AdminPipelineListResponseDto), (status = 403))
)]
/// Lists workspace pipelines for administrators with search and cursor pagination.
///
/// Results are ordered by creation time descending. The cursor is bound to the admin scope and a
/// fingerprint of the search term; a tampered or mismatched cursor is rejected. A one-row lookahead
/// decides whether a next cursor is emitted, and matching execution records are joined by id.
///
/// # Arguments
/// * `state` - Application state providing the database and JWT signing secret.
/// * `auth_user` - Authenticated user; must be an admin.
/// * `query` - Page size, optional cursor, and optional search text.
///
/// # Returns
/// The pipeline page, optional next cursor, and total matching count.
///
/// # Errors
/// Returns `Forbidden` for non-admins, validation errors for bad limits/q/cursors, and database
/// errors when queries fail or rows are missing required fields.
pub async fn list_pipelines(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<PageQuery>,
) -> Result<Json<AdminPipelineListResponseDto>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let limit = query.limit()?;
    let search = query.normalized_q()?;
    let filter_sha256 = filter_fingerprint(&serde_json::json!({"q": search}));
    let scope = format!("admin:{}", auth_user.user_id.0);
    let cursor = query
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
    let db = &state.db.client;
    let query = "
        LET $cur = IF !$cursor { NONE } ELSE {
            (SELECT id, created_at FROM ONLY type::record('workspace', $cursor)
             WHERE ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
                  OR string::lowercase(role_title) CONTAINS string::lowercase($q)));
        };
        RETURN !$cursor OR ($cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp));
        SELECT id, record::id(id) AS raw_id, company_name, role_title, status,
            current_phase, progress_percent, <string>created_at AS created_at
        FROM workspace
        WHERE ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
              OR string::lowercase(role_title) CONTAINS string::lowercase($q))
          AND ($cur = NONE OR created_at < $cur.created_at OR
              (created_at = $cur.created_at AND id < $cur.id))
        ORDER BY created_at DESC, id DESC
        LIMIT $fetch_limit;
        SELECT count() AS total_count FROM workspace
        WHERE ($q = NONE OR string::lowercase(company_name) CONTAINS string::lowercase($q)
              OR string::lowercase(role_title) CONTAINS string::lowercase($q))
        GROUP ALL;
    ";
    let mut res = db
        .query(query)
        .bind(("cursor", cursor.as_ref().map(|cursor| cursor.id.clone())))
        .bind((
            "cursor_timestamp",
            cursor.as_ref().map(|cursor| cursor.timestamp.clone()),
        ))
        .bind(("q", search.clone()))
        .bind(("fetch_limit", limit.saturating_add(1) as i64))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let cursor_valid: Option<bool> = res.take(1).map_err(|error| {
        AppError::Database(format!("Failed to resolve pipeline cursor: {error}"))
    })?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut workspaces: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Pipeline count query returned no total".into()))?;
    let has_more = workspaces.len() > limit;
    workspaces.truncate(limit);

    let next_cursor = if has_more {
        workspaces
            .last()
            .and_then(|workspace| {
                Some(PageCursor {
                    table: "workspace".into(),
                    scope: scope.clone(),
                    filter_sha256: filter_sha256.clone(),
                    timestamp: workspace.get("created_at")?.as_str()?.to_owned(),
                    id: workspace.get("raw_id")?.as_str()?.to_owned(),
                })
            })
            .map(|cursor| encode_cursor(&cursor, state.config.jwt_secret.as_bytes()))
            .transpose()?
    } else {
        None
    };
    let execution_ids: Vec<String> = workspaces
        .iter()
        .filter_map(|workspace| workspace.get("raw_id")?.as_str())
        .map(|workspace_id| format!("exec_{workspace_id}"))
        .collect();
    let mut executions_by_id = std::collections::HashMap::new();
    if !execution_ids.is_empty() {
        let mut exec_res = db
            .query(
                "SELECT *, record::id(id) AS execution_key FROM pipeline_execution WHERE record::id(id) IN $execution_ids;",
            )
            .bind(("execution_ids", execution_ids))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
        let executions: Vec<serde_json::Value> = exec_res.take(0).unwrap_or_default();
        for execution in executions {
            if let Some(id) = execution
                .get("execution_key")
                .and_then(serde_json::Value::as_str)
            {
                executions_by_id.insert(id.to_owned(), execution);
            }
        }
    }

    let pipelines = workspaces
        .into_iter()
        .map(|workspace| {
            let workspace_id = workspace
                .get("raw_id")
                .and_then(serde_json::Value::as_str)
                .ok_or_else(|| AppError::Database("Pipeline row is missing its ID".into()))?
                .to_owned();
            let string_field = |key: &str| {
                workspace
                    .get(key)
                    .and_then(serde_json::Value::as_str)
                    .map(str::to_owned)
                    .ok_or_else(|| AppError::Database(format!("Pipeline row is missing {key}")))
            };
            let progress_percent = workspace
                .get("progress_percent")
                .and_then(serde_json::Value::as_u64)
                .ok_or_else(|| {
                    AppError::Database("Pipeline row is missing progress_percent".into())
                })?;
            let execution = executions_by_id
                .get(&format!("exec_{workspace_id}"))
                .cloned();

            Ok(AdminPipelineItemDto {
                workspace_id,
                company_name: string_field("company_name")?,
                role_title: string_field("role_title")?,
                status: string_field("status")?,
                current_phase: string_field("current_phase")?,
                progress_percent,
                created_at: string_field("created_at")?,
                execution,
            })
        })
        .collect::<Result<Vec<_>, AppError>>()?;
    Ok(Json(AdminPipelineListResponseDto {
        pipelines,
        next_cursor,
        total_count,
    }))
}

/// Returns a workspace's full record and its associated pipeline execution for administrators.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `auth_user` - Authenticated user; must be an admin.
/// * `workspace_id` - Workspace id, optionally `workspace:`-prefixed.
///
/// # Returns
/// JSON containing the cleaned workspace id, the workspace (or null), and the execution (or null).
///
/// # Errors
/// Returns `Forbidden` for non-admins and database errors when either lookup fails.
pub async fn get_pipeline_detail(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(workspace_id): Path<String>,
) -> Result<Json<serde_json::Value>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;
    let clean_id = workspace_id.replace("workspace:", "").replace('`', "");

    let mut ws_res = db
        .query("SELECT * FROM type::record('workspace', $wid);")
        .bind(("wid", clean_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let ws: Option<serde_json::Value> = ws_res.take(0).unwrap_or_default();

    let mut exec_res = db
        .query("SELECT * FROM type::record('pipeline_execution', $eid);")
        .bind(("eid", format!("exec_{clean_id}")))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let exec: Option<serde_json::Value> = exec_res.take(0).unwrap_or_default();

    Ok(Json(serde_json::json!({
        "workspace_id": clean_id,
        "workspace": ws,
        "execution": exec,
    })))
}

#[utoipa::path(
    get,
    path = "/api/v1/admin/pipelines/{workspace_id}/logs",
    params(PageQuery),
    responses((status = 200, body = AdminPipelineLogsResponseDto), (status = 403))
)]
/// Returns a workspace's pipeline logs in ascending time order with cursor pagination.
///
/// The cursor is bound to the admin scope and a fingerprint of the workspace id. A one-row
/// lookahead produces the next cursor, and helper `cursor_*` fields are stripped from the output.
///
/// # Arguments
/// * `state` - Application state providing the database and JWT signing secret.
/// * `auth_user` - Authenticated user; must be an admin.
/// * `workspace_id` - Workspace whose logs are requested.
/// * `query` - Page size and optional cursor.
///
/// # Returns
/// The log page, optional next cursor, total count, and cleaned workspace id.
///
/// # Errors
/// Returns `Forbidden` for non-admins, validation errors for bad limits/cursors, and database
/// errors for failed queries or malformed rows.
pub async fn get_pipeline_logs(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(workspace_id): Path<String>,
    Query(query): Query<PageQuery>,
) -> Result<Json<AdminPipelineLogsResponseDto>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let clean_id = workspace_id.replace("workspace:", "").replace('`', "");
    let limit = query.limit()?;
    let filter_sha256 = filter_fingerprint(&serde_json::json!({"workspace_id": clean_id}));
    let scope = format!("admin:{}", auth_user.user_id.0);
    let cursor = query
        .cursor
        .as_deref()
        .map(|token| {
            decode_cursor(
                token,
                state.config.jwt_secret.as_bytes(),
                "pipeline_log",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let mut res = state
        .db
        .client
        .query(
            "LET $cur = IF !$cursor { NONE } ELSE {
                (SELECT id, timestamp FROM ONLY type::record('pipeline_log', $cursor)
                 WHERE workspace_id = type::record('workspace', $wid));
             };
             RETURN !$cursor OR ($cur != NONE AND $cur.timestamp = type::datetime($cursor_timestamp));
             SELECT *, record::id(id) AS cursor_id, <string>timestamp AS cursor_timestamp
             FROM pipeline_log
             WHERE workspace_id = type::record('workspace', $wid)
               AND ($cur = NONE OR timestamp > $cur.timestamp OR
                   (timestamp = $cur.timestamp AND id > $cur.id))
             ORDER BY timestamp ASC, id ASC
             LIMIT $fetch_limit;
             SELECT count() AS total_count FROM pipeline_log
             WHERE workspace_id = type::record('workspace', $wid)
             GROUP ALL;",
        )
        .bind(("wid", clean_id.clone()))
        .bind(("cursor", cursor.as_ref().map(|cursor| cursor.id.clone())))
        .bind((
            "cursor_timestamp",
            cursor.as_ref().map(|cursor| cursor.timestamp.clone()),
        ))
        .bind(("fetch_limit", limit.saturating_add(1) as i64))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let cursor_valid: Option<bool> = res.take(1).map_err(|error| {
        AppError::Database(format!("Failed to resolve pipeline log cursor: {error}"))
    })?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut logs: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Pipeline log count query returned no total".into()))?;
    let has_more = logs.len() > limit;
    logs.truncate(limit);
    let next_cursor = if has_more {
        logs.last()
            .map(|log| {
                let timestamp = log
                    .get("cursor_timestamp")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| {
                        AppError::Database("Pipeline log is missing its timestamp".into())
                    })?;
                let id = log
                    .get("cursor_id")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| AppError::Database("Pipeline log is missing its ID".into()))?;
                encode_cursor(
                    &PageCursor {
                        table: "pipeline_log".into(),
                        scope: scope.clone(),
                        filter_sha256: filter_sha256.clone(),
                        timestamp: timestamp.to_owned(),
                        id: id.to_owned(),
                    },
                    state.config.jwt_secret.as_bytes(),
                )
            })
            .transpose()?
    } else {
        None
    };
    for log in &mut logs {
        if let Some(fields) = log.as_object_mut() {
            fields.remove("cursor_timestamp");
            fields.remove("cursor_id");
        }
    }
    Ok(Json(AdminPipelineLogsResponseDto {
        workspace_id: clean_id,
        logs,
        next_cursor,
        total_count,
    }))
}

/// Streams a workspace's pipeline logs and status changes as server-sent events.
///
/// Resumes from the `Last-Event-ID` cursor when supplied; otherwise starts at the current tail and
/// replays existing history up to that boundary. Each log event carries an encoded cursor as its
/// SSE id. Status events are emitted only on change, and the stream ends when the workspace reaches
/// `ready` or `failed`. Keep-alives are sent every five seconds.
///
/// # Arguments
/// * `state` - Application state providing the database and JWT signing secret.
/// * `auth_user` - Authenticated user; must be an admin.
/// * `workspace_id` - Workspace whose events are streamed.
/// * `headers` - Request headers, optionally containing `Last-Event-ID`.
///
/// # Returns
/// An SSE stream of `log` and `status` events for the workspace.
///
/// # Errors
/// Returns `Forbidden` for non-admins, `Validation` for an unreadable or invalid cursor, and
/// database errors while resolving the initial boundary.
pub async fn stream_pipeline_events(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(workspace_id): Path<String>,
    headers: HeaderMap,
) -> Result<Sse<impl Stream<Item = Result<Event, Infallible>>>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let clean_id = workspace_id.replace("workspace:", "").replace('`', "");
    let db = state.db.client.clone();
    let scope = format!("admin:{}", auth_user.user_id.0);
    let filter_sha256 = filter_fingerprint(&serde_json::json!({"workspace_id": clean_id}));
    let cursor = headers
        .get("last-event-id")
        .map(|header| {
            header
                .to_str()
                .map_err(|_| AppError::Validation("Invalid cursor".into()))
        })
        .transpose()?
        .map(|token| {
            decode_cursor(
                token,
                state.config.jwt_secret.as_bytes(),
                "pipeline_log",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let boundary = if cursor.is_none() {
        let mut result = db
            .query(
                "SELECT id, timestamp, record::id(id) AS cursor_id, <string>timestamp AS cursor_timestamp \
                 FROM pipeline_log WHERE workspace_id = type::record('workspace', $wid) \
                 ORDER BY timestamp DESC, id DESC LIMIT 1;",
            )
            .bind(("wid", clean_id.clone()))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
        let rows: Vec<serde_json::Value> = result
            .take(0)
            .map_err(|error| AppError::Database(error.to_string()))?;
        rows.first()
            .map(|row| {
                let timestamp = row
                    .get("cursor_timestamp")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| {
                        AppError::Database("Pipeline boundary is missing its timestamp".into())
                    })?
                    .to_owned();
                let id = row
                    .get("cursor_id")
                    .and_then(serde_json::Value::as_str)
                    .ok_or_else(|| {
                        AppError::Database("Pipeline boundary is missing its ID".into())
                    })?
                    .to_owned();
                Ok::<_, AppError>((timestamp, id))
            })
            .transpose()?
    } else {
        None
    };
    let last_timestamp = cursor.as_ref().map(|cursor| cursor.timestamp.clone());
    let last_id = cursor.as_ref().map(|cursor| cursor.id.clone());
    let initial_history = cursor.is_none() && boundary.is_some();
    let cursor_secret = state.config.jwt_secret.as_bytes().to_vec();
    let stream = async_stream::stream! {
        let mut last_timestamp = last_timestamp;
        let mut last_id = last_id;
        let mut initial_history = initial_history;
        let mut last_status: Option<serde_json::Value> = None;
        'events: loop {
            let mut conditions = vec![
                "workspace_id = type::record('workspace', $wid)".to_string(),
            ];
            if last_timestamp.is_some() {
                conditions.push(
                    "(timestamp > type::datetime($last_timestamp) OR \
                     (timestamp = type::datetime($last_timestamp) AND \
                      id > type::record('pipeline_log', $last_id)))"
                        .to_string(),
                );
            }
            if initial_history {
                conditions.push(
                    "(timestamp < type::datetime($upper_timestamp) OR \
                     (timestamp = type::datetime($upper_timestamp) AND \
                      id <= type::record('pipeline_log', $upper_id)))"
                        .to_string(),
                );
            }
            let query = format!(
                "SELECT *, record::id(id) AS cursor_id, <string>timestamp AS cursor_timestamp \
                 FROM pipeline_log WHERE {} ORDER BY timestamp ASC, id ASC LIMIT 100;",
                conditions.join(" AND ")
            );
            let mut logs_query = db.query(&query).bind(("wid", clean_id.clone()));
            if let (Some(timestamp), Some(id)) = (&last_timestamp, &last_id) {
                logs_query = logs_query
                    .bind(("last_timestamp", timestamp.clone()))
                    .bind(("last_id", id.clone()));
            }
            if initial_history {
                if let Some((timestamp, id)) = &boundary {
                    logs_query = logs_query
                        .bind(("upper_timestamp", timestamp.clone()))
                        .bind(("upper_id", id.clone()));
                }
            }
            match logs_query.await {
                Ok(mut res) => match res.take::<Vec<serde_json::Value>>(0) {
                    Ok(logs) => {
                        let batch_is_full = logs.len() == 100;
                        for mut log in logs {
                            let Some(timestamp) = log
                                .get("cursor_timestamp")
                                .and_then(serde_json::Value::as_str)
                                .map(str::to_owned)
                            else {
                                tracing::error!(workspace_id = %clean_id, "pipeline log is missing its cursor timestamp");
                                break 'events;
                            };
                            let Some(id) = log
                                .get("cursor_id")
                                .and_then(serde_json::Value::as_str)
                                .map(str::to_owned)
                            else {
                                tracing::error!(workspace_id = %clean_id, "pipeline log is missing its cursor ID");
                                break 'events;
                            };
                            let event_cursor = PageCursor {
                                table: "pipeline_log".into(),
                                scope: scope.clone(),
                                filter_sha256: filter_sha256.clone(),
                                timestamp: timestamp.clone(),
                                id: id.clone(),
                            };
                            let event_id = match encode_cursor(&event_cursor, &cursor_secret) {
                                Ok(event_id) => event_id,
                                Err(error) => {
                                    tracing::error!(workspace_id = %clean_id, %error, "failed to encode pipeline event cursor");
                                    break 'events;
                                }
                            };
                            last_timestamp = Some(timestamp);
                            last_id = Some(id);
                            if let Some(fields) = log.as_object_mut() {
                                fields.remove("cursor_timestamp");
                                fields.remove("cursor_id");
                            }
                            let payload = serde_json::to_string(&log).unwrap_or_default();
                            yield Ok(Event::default().event("log").id(event_id).data(payload));
                        }
                        if batch_is_full {
                            continue;
                        }
                        initial_history = false;
                    }
                    Err(error) => tracing::warn!(workspace_id = %clean_id, %error, "failed to decode pipeline log batch"),
                },
                Err(error) => tracing::warn!(workspace_id = %clean_id, %error, "failed to query pipeline log batch"),
            }

            let ws_res = db
                .query("SELECT status, current_phase, progress_percent FROM type::record('workspace', $wid);")
                .bind(("wid", clean_id.clone()))
                .await;
            if let Ok(mut r) = ws_res {
                let ws: Option<serde_json::Value> = r.take(0).unwrap_or_default();
                if let Some(w) = ws {
                    if last_status.as_ref() != Some(&w) {
                        last_status = Some(w.clone());
                        let payload = serde_json::to_string(&w).unwrap_or_default();
                        yield Ok(Event::default().event("status").data(payload));
                    }
                    if w["status"] == "ready" || w["status"] == "failed" {
                        break;
                    }
                }
            }

            tokio::time::sleep(Duration::from_millis(500)).await;
        }
    };

    Ok(Sse::new(stream).keep_alive(KeepAlive::new().interval(Duration::from_secs(5))))
}

#[utoipa::path(
    get,
    path = "/api/v1/admin/providers",
    responses(
        (status = 200, description = "Admin platform providers list", body = [AdminProviderDto]),
        (status = 403, description = "Forbidden")
    )
)]
/// Lists configured platform LLM providers for administrators.
///
/// Encrypted keys are never returned; only a `has_key` flag indicates whether one is stored. When
/// no providers are configured, a built-in default list (OpenAI, Anthropic, Gemini, OpenRouter,
/// Ollama) is returned with keys disabled.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `auth_user` - Authenticated user; must be an admin.
///
/// # Returns
/// Provider descriptors safe for administrative display.
///
/// # Errors
/// Returns `Forbidden` for non-admins and a database error when the provider query fails.
pub async fn list_admin_providers(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<Vec<AdminProviderDto>>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;

    let mut res = db
        .query("SELECT * FROM system_llm_provider;")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = res.take(0).unwrap_or_default();

    let mut providers: Vec<AdminProviderDto> = rows
        .into_iter()
        .map(|r| {
            let pkey = r["provider_key"].as_str().unwrap_or_default().to_string();
            let name = r["name"].as_str().unwrap_or(&pkey).to_string();
            let base_url = r["base_url"].as_str().map(|s| s.to_string());
            let enc_key = r["encrypted_api_key"].as_str();
            let has_key = enc_key.map(|k| !k.is_empty()).unwrap_or(false);
            let is_enabled = r["is_enabled"].as_bool().unwrap_or(true);
            let allowed_models = r["allowed_models"]
                .as_array()
                .map(|arr| {
                    arr.iter()
                        .filter_map(|v| v.as_str().map(String::from))
                        .collect()
                })
                .unwrap_or_default();

            AdminProviderDto {
                provider_key: pkey,
                name,
                base_url,
                encrypted_api_key: None,
                is_enabled,
                allowed_models,
                has_key,
            }
        })
        .collect();

    if providers.is_empty() {
        let defaults = [
            ("openai", "OpenAI"),
            ("anthropic", "Anthropic"),
            ("gemini", "Google Gemini"),
            ("openrouter", "OpenRouter"),
            ("ollama", "Ollama (Local)"),
        ];
        for (key, name) in defaults {
            providers.push(AdminProviderDto {
                provider_key: key.to_string(),
                name: name.to_string(),
                base_url: None,
                encrypted_api_key: None,
                is_enabled: true,
                allowed_models: Vec::new(),
                has_key: false,
            });
        }
    }

    Ok(Json(providers))
}

#[utoipa::path(
    post,
    path = "/api/v1/admin/providers",
    request_body = UpsertAdminProviderRequestDto,
    responses(
        (status = 200, description = "Admin platform provider updated"),
        (status = 403, description = "Forbidden")
    )
)]
/// Creates or updates a platform LLM provider for administrators.
///
/// Fields absent from the payload inherit the existing record's values (or defaults). A supplied
/// non-blank base URL is SSRF-validated, and a supplied non-blank API key is encrypted before
/// storage; omitting the key preserves the existing one. The provider key is lowercased.
///
/// # Arguments
/// * `state` - Application state providing the database, encryption service, and SSRF allowlist.
/// * `auth_user` - Authenticated user; must be an admin.
/// * `payload` - Provider key plus optional name, base URL, API key, enabled flag, and models.
///
/// # Returns
/// `200 OK` after the upsert succeeds.
///
/// # Errors
/// Returns `Forbidden` for non-admins, an SSRF/encryption error for unsafe inputs, and a database
/// error when reading or writing the provider fails.
pub async fn upsert_admin_provider(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Json(payload): Json<UpsertAdminProviderRequestDto>,
) -> Result<axum::http::StatusCode, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;
    let crypto = crate::shared::encryption::CryptoService::new(&state.config.encryption_key);

    let pkey = payload.provider_key.to_lowercase();
    let mut existing_res = db
        .query("SELECT name, base_url, encrypted_api_key, is_enabled, allowed_models FROM type::record('system_llm_provider', $pkey);")
        .bind(("pkey", pkey.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let existing_rows: Vec<serde_json::Value> = existing_res.take(0).unwrap_or_default();
    let existing_row = existing_rows.first();

    let name = payload
        .name
        .or_else(|| existing_row.and_then(|r| r["name"].as_str().map(str::to_string)))
        .unwrap_or_else(|| pkey.clone());
    let is_enabled = payload
        .is_enabled
        .or_else(|| existing_row.and_then(|r| r["is_enabled"].as_bool()))
        .unwrap_or(true);
    let allowed_models = payload
        .allowed_models
        .or_else(|| {
            existing_row
                .and_then(|r| r["allowed_models"].as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|v| v.as_str().map(str::to_string))
                        .collect::<Vec<_>>()
                })
        })
        .unwrap_or_default();

    let resolved_base_url = match payload.base_url {
        Some(url) if !url.trim().is_empty() => {
            let trimmed = url.trim();
            crate::shared::ssrf::resolve_and_verify_url(
                trimmed,
                false,
                &state.config.allowed_private_hosts,
            )
            .await?;
            Some(trimmed.to_string())
        }
        Some(_) => None,
        None => existing_row
            .and_then(|r| r.get("base_url"))
            .and_then(|v| v.as_str())
            .map(str::to_string),
    };

    let enc_key = match payload.api_key.as_deref() {
        Some(raw) if !raw.trim().is_empty() => Some(crypto.encrypt(raw.trim())?),
        _ => existing_row
            .and_then(|r| r.get("encrypted_api_key"))
            .and_then(|v| v.as_str())
            .map(str::to_string),
    };

    let query = if enc_key.is_some() {
        "
        UPSERT type::record('system_llm_provider', $pkey) SET
            provider_key = $pkey,
            name = $name,
            base_url = $base_url,
            encrypted_api_key = $enc_key,
            is_enabled = $is_enabled,
            allowed_models = $allowed_models,
            updated_at = time::now();
        "
    } else {
        "
        UPSERT type::record('system_llm_provider', $pkey) SET
            provider_key = $pkey,
            name = $name,
            base_url = $base_url,
            is_enabled = $is_enabled,
            allowed_models = $allowed_models,
            updated_at = time::now();
        "
    };

    let mut q = db
        .query(query)
        .bind(("pkey", pkey.clone()))
        .bind(("name", name))
        .bind(("base_url", resolved_base_url))
        .bind(("is_enabled", is_enabled))
        .bind(("allowed_models", allowed_models));

    if let Some(ek) = enc_key {
        q = q.bind(("enc_key", ek));
    }

    q.await
        .and_then(|r| r.check())
        .map_err(|e| AppError::Database(format!("Failed to save admin provider: {e}")))?;

    Ok(axum::http::StatusCode::OK)
}

#[utoipa::path(
    get,
    path = "/api/v1/admin/settings",
    responses(
        (status = 200, description = "Admin dynamic system settings", body = serde_json::Value),
        (status = 403, description = "Forbidden")
    )
)]
/// Returns all dynamic system configuration entries as a key/value object for administrators.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `auth_user` - Authenticated user; must be an admin.
///
/// # Returns
/// A JSON object mapping each `system_config` key to its stored value.
///
/// # Errors
/// Returns `Forbidden` for non-admins and a database error when the config query fails.
pub async fn get_admin_settings(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<serde_json::Value>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;

    let mut res = db
        .query("SELECT key, value, is_secret, updated_at FROM `system_config`;")
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = res.take(0).unwrap_or_default();

    let mut map = serde_json::Map::new();
    for r in rows {
        if let Some(key) = r["key"].as_str() {
            map.insert(key.to_string(), r["value"].clone());
        }
    }

    Ok(Json(serde_json::Value::Object(map)))
}

#[utoipa::path(
    put,
    path = "/api/v1/admin/settings",
    request_body = serde_json::Value,
    responses(
        (status = 200, description = "Admin settings updated"),
        (status = 403, description = "Forbidden")
    )
)]
/// Upserts each key/value pair in the JSON payload into `system_config` for administrators.
///
/// Non-object payloads are accepted but perform no writes. Entries are written sequentially and
/// marked non-secret with the acting admin as `updated_by`; the operation is not transactional.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `auth_user` - Authenticated user; must be an admin and is recorded as the updater.
/// * `payload` - JSON object of configuration keys to new values.
///
/// # Returns
/// `200 OK` after processing all entries.
///
/// # Errors
/// Returns `Forbidden` for non-admins and a database error for the first failed upsert, including
/// the offending key.
pub async fn update_admin_settings(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Json(payload): Json<serde_json::Value>,
) -> Result<axum::http::StatusCode, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;

    if let Some(map) = payload.as_object() {
        for (key, val) in map {
            let query = "
                UPSERT type::record('system_config', $key) SET
                    key = $key,
                    value = $val,
                    is_secret = false,
                    updated_by = type::record('user', $uid),
                    updated_at = time::now();
            ";
            db.query(query)
                .bind(("key", key.clone()))
                .bind(("val", val.clone()))
                .bind(("uid", auth_user.user_id.0.clone()))
                .await
                .and_then(|r| r.check())
                .map_err(|e| AppError::Database(format!("Failed to update config {key}: {e}")))?;
        }
    }

    Ok(axum::http::StatusCode::OK)
}

#[derive(Debug, serde::Serialize, utoipa::ToSchema)]
pub struct AdminUserSummaryDto {
    pub id: String,
    pub email: String,
    pub name: String,
    pub role: String,
    pub status: String,
    pub totp_enabled: bool,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, serde::Serialize, utoipa::ToSchema)]
pub struct AdminUserListResponseDto {
    pub items: Vec<AdminUserSummaryDto>,
    pub total: usize,
}

#[derive(Debug, serde::Deserialize)]
pub struct ListAdminUsersQuery {
    pub q: Option<String>,
    pub limit: Option<usize>,
}

#[derive(Debug, serde::Deserialize, utoipa::ToSchema)]
pub struct UpdateAdminUserRequestDto {
    pub role: Option<String>,
    pub status: Option<String>,
}

fn normalize_user_record_id(val: Option<&serde_json::Value>) -> String {
    match val {
        Some(serde_json::Value::String(s)) => s.strip_prefix("user:").unwrap_or(s).to_string(),
        Some(serde_json::Value::Object(obj)) => obj
            .get("id")
            .and_then(|inner| inner.get("String").or(Some(inner)))
            .and_then(|v| v.as_str())
            .unwrap_or_default()
            .to_string(),
        _ => String::new(),
    }
}

fn map_admin_user_row(row: &serde_json::Value) -> AdminUserSummaryDto {
    AdminUserSummaryDto {
        id: normalize_user_record_id(row.get("id")),
        email: row["email"].as_str().unwrap_or_default().to_string(),
        name: row["name"].as_str().unwrap_or_default().to_string(),
        role: row["role"].as_str().unwrap_or("member").to_string(),
        status: row["status"].as_str().unwrap_or("active").to_string(),
        totp_enabled: row["totp_enabled"].as_bool().unwrap_or(false),
        created_at: row["created_at"].as_str().unwrap_or_default().to_string(),
        updated_at: row["updated_at"].as_str().unwrap_or_default().to_string(),
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/admin/users",
    responses(
        (status = 200, description = "List of platform users for admins", body = AdminUserListResponseDto),
        (status = 403, description = "Forbidden")
    )
)]
pub async fn list_admin_users(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<ListAdminUsersQuery>,
) -> Result<Json<AdminUserListResponseDto>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let db = &state.db.client;
    let limit = query.limit.unwrap_or(50).clamp(1, 100);
    let search = query
        .q
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(str::to_lowercase);

    let sql = if search.is_some() {
        "SELECT id, email, name, role, status, totp_enabled, created_at, updated_at
         FROM user
         WHERE string::contains(string::lowercase(email), $q)
            OR string::contains(string::lowercase(name), $q)
         ORDER BY created_at DESC
         LIMIT $limit;"
    } else {
        "SELECT id, email, name, role, status, totp_enabled, created_at, updated_at
         FROM user
         ORDER BY created_at DESC
         LIMIT $limit;"
    };

    let mut q_builder = db.query(sql).bind(("limit", limit));
    if let Some(ref s) = search {
        q_builder = q_builder.bind(("q", s.clone()));
    }

    let mut res = q_builder
        .await
        .map_err(|e| AppError::Database(format!("Failed to list users: {e}")))?;

    let rows: Vec<serde_json::Value> = res.take(0).unwrap_or_default();
    let items: Vec<AdminUserSummaryDto> = rows.iter().map(map_admin_user_row).collect();
    let total = items.len();
    Ok(Json(AdminUserListResponseDto { items, total }))
}

#[utoipa::path(
    patch,
    path = "/api/v1/admin/users/{user_id}",
    request_body = UpdateAdminUserRequestDto,
    responses(
        (status = 200, description = "Updated user record", body = AdminUserSummaryDto),
        (status = 400, description = "Validation error"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "User not found")
    )
)]
pub async fn update_admin_user(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(user_id): Path<String>,
    Json(payload): Json<UpdateAdminUserRequestDto>,
) -> Result<Json<AdminUserSummaryDto>, AppError> {
    verify_admin(&state, &auth_user.user_id.0).await?;
    let target_id = user_id.trim().strip_prefix("user:").unwrap_or(user_id.trim()).to_string();
    if target_id.is_empty() {
        return Err(AppError::Validation("User ID must not be empty".into()));
    }

    if let Some(ref role) = payload.role {
        if role != "admin" && role != "member" {
            return Err(AppError::Validation("Role must be 'admin' or 'member'".into()));
        }
        if target_id == auth_user.user_id.0 && role != "admin" {
            return Err(AppError::Validation(
                "You cannot demote your own admin account".into(),
            ));
        }
    }

    if let Some(ref status) = payload.status {
        if status != "active" && status != "disabled" {
            return Err(AppError::Validation("Status must be 'active' or 'disabled'".into()));
        }
        if target_id == auth_user.user_id.0 && status == "disabled" {
            return Err(AppError::Validation(
                "You cannot disable your own admin account".into(),
            ));
        }
    }

    if payload.role.is_none() && payload.status.is_none() {
        return Err(AppError::Validation("Provide role or status to update".into()));
    }

    let db = &state.db.client;
    let mut sets = vec!["updated_at = time::now()"];
    if payload.role.is_some() {
        sets.push("role = $role");
    }
    if payload.status.is_some() {
        sets.push("status = $status");
    }

    let sql = format!(
        "UPDATE type::record('user', $uid) SET {} RETURN id, email, name, role, status, totp_enabled, created_at, updated_at;",
        sets.join(", ")
    );

    let mut q = db.query(&sql).bind(("uid", target_id.clone()));
    if let Some(ref role) = payload.role {
        q = q.bind(("role", role.clone()));
    }
    if let Some(ref status) = payload.status {
        q = q.bind(("status", status.clone()));
    }

    let mut res = q
        .await
        .map_err(|e| AppError::Database(format!("Failed to update user: {e}")))?;

    let updated: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let row = updated.ok_or_else(|| AppError::NotFound("User not found".into()))?;

    if payload.status.as_deref() == Some("disabled") {
        db.query("UPDATE auth_session SET revoked = true WHERE user_id = type::record('user', $uid);")
            .bind(("uid", target_id))
            .await
            .and_then(|r| r.check())
            .map_err(|e| AppError::Database(format!("Failed to revoke user sessions: {e}")))?;
    }

    Ok(Json(map_admin_user_row(&row)))
}
