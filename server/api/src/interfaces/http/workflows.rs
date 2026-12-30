use std::collections::HashMap;
use std::convert::Infallible;
use std::time::Duration;

use axum::{
    extract::{Path, Query, State},
    http::{HeaderMap, StatusCode},
    response::sse::{Event, KeepAlive, Sse},
    routing::{get, post},
    Json, Router,
};
use serde::Deserialize;
use tokio_stream::Stream;
use utoipa::{IntoParams, ToSchema};

use crate::{
    contexts::{
        workflow::domain::{RunOwnership, WorkflowRunId},
        workspace::domain::WorkspaceId,
    },
    interfaces::http::{
        extractors::authenticated_user::AuthenticatedUser,
        workflow_dtos::{
            bare_run_id, AgentExecution, AgentExecutionsPageResponse, ArtifactsPageResponse,
            DelegationGraphResponse, DelegationsPageResponse, LogsPageResponse, RunsPageResponse,
            TaskGraphResponse, WorkflowDefinition, WorkflowRun, WorkflowTask, WorkflowType,
        },
        workspaces::{auth_check::verify_workspace_owner, start_workspace_run, AppState},
    },
    shared::error::AppError,
};

const DEFAULT_PAGE_SIZE: usize = 50;
const MAX_PAGE_SIZE: usize = 100;

/// Normalises and validates a pagination limit for collection endpoints.
///
/// Defaults to [`DEFAULT_PAGE_SIZE`] when absent and rejects values outside
/// `1..=MAX_PAGE_SIZE`.
///
/// # Arguments
/// * `limit` - Optional caller-supplied page size.
///
/// # Returns
/// The effective page size as `u32`.
///
/// # Errors
/// Returns [`AppError::Validation`] when the value is out of range.
fn normalize_collection_limit(limit: Option<usize>) -> Result<u32, AppError> {
    let limit = limit.unwrap_or(DEFAULT_PAGE_SIZE);
    if !(1..=MAX_PAGE_SIZE).contains(&limit) {
        return Err(AppError::Validation(format!(
            "limit must be between 1 and {MAX_PAGE_SIZE}"
        )));
    }
    Ok(limit as u32)
}

/// Validates an optional opaque collection cursor.
///
/// Accepts only non-empty ASCII alphanumeric strings containing `_` or `-`, matching
/// the cursor alphabet emitted by intelligence.
///
/// # Arguments
/// * `cursor` - Optional cursor supplied by the caller.
///
/// # Returns
/// `Ok(None)` when absent, or `Ok(Some(cursor))` when valid.
///
/// # Errors
/// Returns [`AppError::Validation`] for empty or malformed cursors.
fn validate_collection_cursor(cursor: Option<String>) -> Result<Option<String>, AppError> {
    if let Some(value) = cursor {
        if value.is_empty()
            || !value
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_' || byte == b'-')
        {
            return Err(AppError::Validation("Invalid cursor".into()));
        }
        return Ok(Some(value));
    }
    Ok(None)
}

#[derive(Debug, Clone, Deserialize, ToSchema)]
#[serde(deny_unknown_fields)]
pub struct TriggerWorkflowRunRequestDto {
    pub workflow_id: String,
    pub workspace_id: String,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct ListRunsQuery {
    pub workspace_id: Option<String>,
    pub status: Option<String>,
    #[serde(rename = "type")]
    #[param(rename = "type")]
    pub run_type: Option<WorkflowType>,
    pub limit: Option<usize>,
    pub cursor: Option<String>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct EventStreamQuery {
    pub after_seq: Option<u64>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct LogsQuery {
    pub cursor: Option<String>,
    pub limit: Option<u32>,
    pub severity: Option<String>,
    pub task_id: Option<String>,
    pub execution_id: Option<String>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct EventsHistoryQuery {
    pub after_seq: Option<i64>,
    pub limit: Option<u32>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct AgentToolsQuery {
    pub cursor: Option<String>,
    pub limit: Option<u32>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct RunItemsQuery {
    pub cursor: Option<String>,
    pub limit: Option<usize>,
}

#[derive(Debug, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct ToolOutputQuery {
    pub offset: Option<u32>,
    pub limit: Option<u32>,
}
/// Builds the workflow router exposing run listing, detail, graph, log, event, and
/// cancellation endpoints.
///
/// # Arguments
/// * `state` - Application state shared by the handlers.
///
/// # Returns
/// A [`Router`] with all workflow routes attached and state applied.
pub fn workflow_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/workflows", get(list_workflows))
        .route(
            "/api/v1/workflows/runs",
            get(list_workflow_runs).post(trigger_workflow_run),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}",
            get(get_workflow_run).delete(delete_workflow_run),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/graph",
            get(get_workflow_run_graph),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/delegations/graph",
            get(get_workflow_run_delegation_graph),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/events",
            get(workflow_run_events),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/events/history",
            get(get_workflow_run_events_history),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/logs",
            get(get_workflow_run_logs),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/tasks/{task_id}",
            get(get_workflow_run_task),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/agents",
            get(list_workflow_run_agents),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/agents/{execution_id}",
            get(get_workflow_run_agent),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/agents/{execution_id}/tools",
            get(list_workflow_run_agent_tools),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/tools/{tool_invocation_id}/output",
            get(get_workflow_run_tool_output),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/delegations",
            get(get_workflow_run_delegations),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/artifacts",
            get(get_workflow_run_artifacts),
        )
        .route(
            "/api/v1/workflows/runs/{run_id}/cancel",
            post(cancel_workflow_run),
        )
        .with_state(state)
}

/// Authorizes the caller against a run id and returns the run's ownership record.
///
/// # Arguments
/// * `state` - Application state providing the workflow service.
/// * `user` - Authenticated caller.
/// * `run_id` - Raw run id from the request path.
///
/// # Returns
/// The [`RunOwnership`] proving the caller may access the run.
///
/// # Errors
/// Returns [`AppError::NotFound`] when the run id is malformed or the caller does not
/// own the run.
async fn authorize(
    state: &AppState,
    user: &AuthenticatedUser,
    run_id: &str,
) -> Result<RunOwnership, AppError> {
    let run_id = WorkflowRunId::new(run_id)
        .map_err(|_| AppError::NotFound("Workflow run not found".into()))?;
    state
        .workflow_service
        .authorize_run(&run_id, &user.user_id)
        .await
}

/// Verifies that an intelligence response object belongs to the authorized run.
///
/// # Arguments
/// * `expected` - Ownership record for the requested run.
/// * `actual_run_id` - Run id embedded in the upstream response.
///
/// # Returns
/// `Ok(())` when the ids match after record-id normalisation.
///
/// # Errors
/// Logs the mismatch and returns [`AppError::ExternalService`] when they differ.
fn ensure_same_run(expected: &RunOwnership, actual_run_id: &str) -> Result<(), AppError> {
    if bare_run_id(actual_run_id) == expected.run_id.0 {
        Ok(())
    } else {
        tracing::error!(expected = %expected.run_id, actual = %actual_run_id, "intelligence returned an object for a different run");
        Err(AppError::ExternalService(
            "Intelligence response referenced a different run".into(),
        ))
    }
}

/// Lists the workflow definitions available to the caller.
///
/// Requires authentication. Definitions are fetched from the intelligence service.
///
/// # Arguments
/// * `state` - Application state providing the gRPC client.
/// * `_auth_user` - Authenticated caller (authorization only).
///
/// # Returns
/// All workflow definitions.
///
/// # Errors
/// Propagates intelligence/gRPC failures as [`AppError`].
#[utoipa::path(
    get,
    path = "/api/v1/workflows",
    tag = "workflows",
    responses(
        (status = 200, description = "Workflow definitions", body = Vec<WorkflowDefinition>),
        (status = 401, description = "Unauthenticated"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn list_workflows(
    State(state): State<AppState>,
    _auth_user: AuthenticatedUser,
) -> Result<Json<Vec<WorkflowDefinition>>, AppError> {
    Ok(Json(state.grpc_client.list_workflows().await?))
}

/// Lists a page of the caller's workflow runs, optionally filtered by workspace, status,
/// and run type.
///
/// Requires authentication. The run id page is resolved by the workflow service using
/// the caller's id (enforcing ownership), then hydrated from intelligence; upstream runs
/// outside the requested ids are dropped with a warning. A limit outside `1..=100`
/// yields 400; a workspace the caller does not own yields 403/404.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller whose runs are listed.
/// * `query` - Workspace/status/type filters plus limit and cursor.
///
/// # Returns
/// A page of runs in the order returned by the workflow service, with the next cursor.
///
/// # Errors
/// Returns [`AppError::Validation`] for an invalid limit and propagates service/gRPC errors.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs",
    tag = "workflows",
    params(ListRunsQuery),
    responses(
        (status = 200, description = "Page of the caller's workflow runs", body = RunsPageResponse),
        (status = 400, description = "Invalid cursor or limit"),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "workspace_id not owned by caller"),
        (status = 404, description = "workspace_id not found"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn list_workflow_runs(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<ListRunsQuery>,
) -> Result<Json<RunsPageResponse>, AppError> {
    let limit = query.limit.unwrap_or(DEFAULT_PAGE_SIZE);
    if !(1..=MAX_PAGE_SIZE).contains(&limit) {
        return Err(AppError::Validation(format!(
            "limit must be between 1 and {MAX_PAGE_SIZE}"
        )));
    }
    let workspace_id = query
        .workspace_id
        .as_deref()
        .map(|id| WorkspaceId(id.to_string()));
    let run_type = query.run_type.map(|t| match t {
        WorkflowType::Static => "static",
        WorkflowType::Dynamic => "dynamic",
        WorkflowType::Hybrid => "hybrid",
    });

    let (run_ids, next_cursor) = state
        .workflow_service
        .list_user_run_ids(
            &auth_user.user_id,
            workspace_id.as_ref(),
            query.status.as_deref(),
            run_type,
            limit,
            query.cursor.as_deref(),
        )
        .await?;

    if run_ids.is_empty() {
        return Ok(Json(RunsPageResponse {
            items: Vec::new(),
            next_cursor: None,
        }));
    }

    let ids_vec: Vec<String> = run_ids.iter().map(|r| r.0.clone()).collect();
    let page: RunsPageResponse = state
        .grpc_client
        .list_runs(ids_vec, None, None, None, run_ids.len() as u32, None)
        .await?;

    let mut by_id: HashMap<String, WorkflowRun> = page
        .items
        .into_iter()
        .map(|mut r| {
            r.normalize_record_ids();
            (r.bare_id().to_string(), r)
        })
        .collect();
    let items = run_ids
        .iter()
        .filter_map(|id| by_id.remove(&id.0))
        .collect();
    if !by_id.is_empty() {
        tracing::warn!(extra = ?by_id.keys().collect::<Vec<_>>(), "intelligence returned runs outside the requested run_ids; dropped");
    }

    Ok(Json(RunsPageResponse { items, next_cursor }))
}

/// Starts a new workflow run in a workspace owned by the caller.
///
/// Requires authentication and verifies workspace ownership before forwarding to the
/// workflow service. An `Idempotency-Key` header is forwarded so retries dedupe; an
/// unknown workflow id yields 400 and reused keys with different requests yield 409.
///
/// # Arguments
/// * `state` - Application state providing the database and workflow service.
/// * `auth_user` - Authenticated caller starting the run.
/// * `headers` - Request headers, read for `Idempotency-Key`.
/// * `payload` - Workflow and workspace identifiers.
///
/// # Returns
/// `201 Created` with the newly created run.
///
/// # Errors
/// Returns [`AppError`] for ownership/authorization failures, unknown workflows,
/// idempotency conflicts, or intelligence errors.
#[utoipa::path(
    post,
    path = "/api/v1/workflows/runs",
    tag = "workflows",
    request_body = TriggerWorkflowRunRequestDto,
    params(("Idempotency-Key" = Option<String>, Header, description = "Forwarded to intelligence to dedupe retries")),
    responses(
        (status = 201, description = "Workflow run created", body = WorkflowRun),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "Workspace not owned by caller"),
        (status = 404, description = "Workspace not found"),
        (status = 400, description = "Unknown workflow_id"),
        (status = 422, description = "Invalid body (including unknown fields such as user_id)"),
        (status = 409, description = "Idempotency-Key reused with a different request"),
        (status = 502, description = "Intelligence error or contract mismatch"),
        (status = 503, description = "Intelligence unavailable")
    )
)]
pub async fn trigger_workflow_run(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    headers: HeaderMap,
    Json(payload): Json<TriggerWorkflowRunRequestDto>,
) -> Result<(StatusCode, Json<WorkflowRun>), AppError> {
    let workspace_id = payload
        .workspace_id
        .replace("workspace:", "")
        .replace('`', "");
    verify_workspace_owner(&state.db.client, &workspace_id, &auth_user.user_id.0).await?;

    let idempotency_key = headers.get("idempotency-key").and_then(|v| v.to_str().ok());
    let mut run = start_workspace_run(
        &state,
        &auth_user.user_id,
        &workspace_id,
        payload.workflow_id,
        idempotency_key,
    )
    .await?;
    run.normalize_record_ids();
    Ok((StatusCode::CREATED, Json(run)))
}

/// Returns a snapshot of one workflow run owned by the caller.
///
/// Requires authentication and run ownership authorization. The response is verified to
/// reference the requested run before ids are normalised.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
///
/// # Returns
/// The run snapshot.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and
/// [`AppError::ExternalService`] on contract mismatch.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}",
    tag = "workflows",
    params(("run_id" = String, Path)),
    responses(
        (status = 200, description = "Workflow run snapshot", body = WorkflowRun),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
) -> Result<Json<WorkflowRun>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let mut run: WorkflowRun = state.grpc_client.get_run(&owned.run_id.0).await?;
    ensure_same_run(&owned, &run.id)?;
    run.normalize_record_ids();
    Ok(Json(run))
}

/// Returns the task dependency graph for a run owned by the caller.
///
/// Requires authentication and run ownership authorization.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
///
/// # Returns
/// The task graph for the run.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/graph",
    tag = "workflows",
    params(("run_id" = String, Path)),
    responses(
        (status = 200, description = "Task dependency graph", body = TaskGraphResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_graph(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
) -> Result<Json<TaskGraphResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    Ok(Json(
        state.grpc_client.get_task_graph(&owned.run_id.0).await?,
    ))
}

/// Returns the agent delegation graph for a run owned by the caller.
///
/// Requires authentication and run ownership authorization.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
///
/// # Returns
/// The delegation graph for the run.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/delegations/graph",
    tag = "workflows",
    params(("run_id" = String, Path)),
    responses(
        (status = 200, description = "Agent delegation graph", body = DelegationGraphResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_delegation_graph(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
) -> Result<Json<DelegationGraphResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    Ok(Json(
        state
            .grpc_client
            .get_delegation_graph(&owned.run_id.0)
            .await?,
    ))
}

/// Streams a run's execution events as server-sent events.
///
/// Requires authentication and run ownership authorization. Resumption starts after
/// `after_seq`, falling back to the `Last-Event-ID` header and then 0. Frames carry the
/// sequence as SSE `id`, the event type as `event`, and the event JSON as `data`, with a
/// 15-second keep-alive.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `headers` - Request headers, read for `Last-Event-ID`.
/// * `run_id` - Run id from the path.
/// * `query` - Optional `after_seq` resume cursor.
///
/// # Returns
/// An SSE stream of execution events.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and propagates gRPC errors.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/events",
    tag = "workflows",
    params(
        ("run_id" = String, Path),
        EventStreamQuery,
        ("Last-Event-ID" = Option<String>, Header, description = "Resume cursor, used only when after_seq is absent")
    ),
    responses(
        (status = 200, description = "text/event-stream of ExecutionEvent frames (id: seq, event: type, data: ExecutionEvent JSON)", content_type = "text/event-stream"),
        (status = 404, description = "Unknown run or not owned by caller")
    )
)]
pub async fn workflow_run_events(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    headers: HeaderMap,
    Path(run_id): Path<String>,
    Query(query): Query<EventStreamQuery>,
) -> Result<Sse<impl Stream<Item = Result<Event, Infallible>>>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;

    let after_seq = query.after_seq.unwrap_or_else(|| {
        headers
            .get("last-event-id")
            .and_then(|v| v.to_str().ok())
            .and_then(|v| v.trim().parse().ok())
            .unwrap_or(0)
    });

    let stream = state
        .grpc_client
        .stream_run_events(owned.run_id.0.clone(), after_seq)
        .await?;
    Ok(Sse::new(stream).keep_alive(KeepAlive::new().interval(Duration::from_secs(15))))
}

/// Returns a page of execution logs for a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Defaults to 50 entries and
/// accepts a limit in `1..=100`; every returned log entry is checked to reference the
/// authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `query` - Cursor, limit, severity, task, and execution filters.
///
/// # Returns
/// A page of logs.
///
/// # Errors
/// Returns [`AppError::Validation`] for an invalid limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] if an entry references another run.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/logs",
    tag = "workflows",
    params(("run_id" = String, Path), LogsQuery),
    responses(
        (status = 200, description = "Page of execution logs", body = LogsPageResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_logs(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
    Query(query): Query<LogsQuery>,
) -> Result<Json<LogsPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let limit = normalize_collection_limit(query.limit.map(|value| value as usize))?;
    let page: LogsPageResponse = state
        .grpc_client
        .get_logs(
            &owned.run_id.0,
            query.cursor,
            limit,
            query.severity,
            query.task_id,
            query.execution_id,
        )
        .await?;
    for entry in &page.items {
        ensure_same_run(&owned, &entry.run_id)?;
    }
    Ok(Json(page))
}

/// Returns details for one task within a run owned by the caller.
///
/// Requires authentication and run ownership authorization; the task is verified to
/// reference the authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `task_id` - Task id from the path.
///
/// # Returns
/// The task details.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and
/// [`AppError::ExternalService`] if the task references another run.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/tasks/{task_id}",
    tag = "workflows",
    params(("run_id" = String, Path), ("task_id" = String, Path)),
    responses(
        (status = 200, description = "Task details", body = WorkflowTask),
        (status = 404, description = "Unknown run/task or run not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_task(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((run_id, task_id)): Path<(String, String)>,
) -> Result<Json<WorkflowTask>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let task: WorkflowTask = state
        .grpc_client
        .get_task(&owned.run_id.0, &task_id)
        .await?;
    ensure_same_run(&owned, &task.run_id)?;
    Ok(Json(task))
}

/// Returns details for one agent execution within a run owned by the caller.
///
/// Requires authentication and run ownership authorization; the execution is verified
/// to reference the authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `execution_id` - Agent execution id from the path.
///
/// # Returns
/// The agent execution details.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and
/// [`AppError::ExternalService`] if the execution references another run.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/agents/{execution_id}",
    tag = "workflows",
    params(("run_id" = String, Path), ("execution_id" = String, Path)),
    responses(
        (status = 200, description = "Agent execution details", body = AgentExecution),
        (status = 404, description = "Unknown run/execution or run not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_agent(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((run_id, execution_id)): Path<(String, String)>,
) -> Result<Json<AgentExecution>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let agent: AgentExecution = state
        .grpc_client
        .get_agent(&owned.run_id.0, &execution_id)
        .await?;
    ensure_same_run(&owned, &agent.run_id)?;
    Ok(Json(agent))
}

/// Lists a page of agent executions for a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Cursor and limit are
/// validated (`1..=100`), and each agent is verified to reference the authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `query` - Optional cursor and page size.
///
/// # Returns
/// A page of agent executions.
///
/// # Errors
/// Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/agents",
    tag = "workflows",
    params(("run_id" = String, Path), RunItemsQuery),
    responses(
        (status = 200, description = "Agent executions in this run", body = AgentExecutionsPageResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn list_workflow_run_agents(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
    Query(query): Query<RunItemsQuery>,
) -> Result<Json<AgentExecutionsPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let cursor = validate_collection_cursor(query.cursor)?;
    let page = state
        .grpc_client
        .list_agents(
            &owned.run_id.0,
            cursor,
            normalize_collection_limit(query.limit)?,
        )
        .await?;
    for agent in &page.items {
        ensure_same_run(&owned, &agent.run_id)?;
    }
    Ok(Json(page))
}

/// Returns historical execution events for a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Defaults to `after_seq = 0`
/// and `limit = 50`, accepting a limit in `1..=100`; each event is verified to reference
/// the authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `query` - Optional starting sequence and page size.
///
/// # Returns
/// A page of historical events.
///
/// # Errors
/// Returns [`AppError::Validation`] for an invalid limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] if an event references another run.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/events/history",
    tag = "workflows",
    params(("run_id" = String, Path), EventsHistoryQuery),
    responses(
        (status = 200, description = "Historical execution events", body = crate::interfaces::http::workflow_dtos::EventsHistoryPageResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_events_history(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
    Query(query): Query<EventsHistoryQuery>,
) -> Result<Json<crate::interfaces::http::workflow_dtos::EventsHistoryPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let limit = normalize_collection_limit(query.limit.map(|value| value as usize))?;
    let page: crate::interfaces::http::workflow_dtos::EventsHistoryPageResponse = state
        .grpc_client
        .get_events_history(&owned.run_id.0, query.after_seq.unwrap_or(0), limit)
        .await?;
    for e in &page.events {
        ensure_same_run(&owned, &e.run_id)?;
    }
    Ok(Json(page))
}

/// Lists tool invocations for one agent execution in a run owned by the caller.
///
/// Requires authentication and run ownership authorization. The agent is first fetched
/// and verified, then the tool page is requested with a validated cursor and limit; any
/// invocation referencing another execution is rejected as a contract mismatch.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `execution_id` - Agent execution id from the path.
/// * `query` - Optional cursor and page size.
///
/// # Returns
/// A page of tool invocations for the execution.
///
/// # Errors
/// Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] on run/execution mismatch.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/agents/{execution_id}/tools",
    tag = "workflows",
    params(("run_id" = String, Path), ("execution_id" = String, Path), AgentToolsQuery),
    responses(
        (status = 200, description = "Tool invocations for this agent execution", body = crate::interfaces::http::workflow_dtos::ToolInvocationsPageResponse),
        (status = 404, description = "Unknown run/execution or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn list_workflow_run_agent_tools(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((run_id, execution_id)): Path<(String, String)>,
    Query(query): Query<AgentToolsQuery>,
) -> Result<Json<crate::interfaces::http::workflow_dtos::ToolInvocationsPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let agent: AgentExecution = state
        .grpc_client
        .get_agent(&owned.run_id.0, &execution_id)
        .await?;
    ensure_same_run(&owned, &agent.run_id)?;

    let cursor = validate_collection_cursor(query.cursor)?;
    let page: crate::interfaces::http::workflow_dtos::ToolInvocationsPageResponse = state
        .grpc_client
        .list_agent_tools(
            &owned.run_id.0,
            &execution_id,
            cursor,
            normalize_collection_limit(query.limit.map(|value| value as usize))?,
        )
        .await?;
    for item in &page.items {
        if item.execution_id != execution_id {
            tracing::error!(expected = %execution_id, actual = %item.execution_id, "tool invocation belongs to a different execution");
            return Err(AppError::ExternalService(
                "Intelligence response referenced a different execution".into(),
            ));
        }
    }
    Ok(Json(page))
}

/// Returns a chunk of a tool invocation's output.
///
/// Requires authentication and run ownership authorization. Defaults to offset 0 and
/// limit 1000; the response is verified to reference the requested invocation.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `tool_invocation_id` - Tool invocation id from the path.
/// * `query` - Optional byte offset and chunk size.
///
/// # Returns
/// The requested output chunk.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown and
/// [`AppError::ExternalService`] if the response references another invocation.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/tools/{tool_invocation_id}/output",
    tag = "workflows",
    params(("run_id" = String, Path), ("tool_invocation_id" = String, Path), ToolOutputQuery),
    responses(
        (status = 200, description = "Chunked tool invocation output", body = crate::interfaces::http::workflow_dtos::ToolOutputResponse),
        (status = 404, description = "Unknown run/tool or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_tool_output(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((run_id, tool_invocation_id)): Path<(String, String)>,
    Query(query): Query<ToolOutputQuery>,
) -> Result<Json<crate::interfaces::http::workflow_dtos::ToolOutputResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let output: crate::interfaces::http::workflow_dtos::ToolOutputResponse = state
        .grpc_client
        .get_tool_output(
            &owned.run_id.0,
            &tool_invocation_id,
            query.offset.unwrap_or(0),
            query.limit.unwrap_or(1000),
        )
        .await?;
    if output.tool_invocation_id != tool_invocation_id {
        tracing::error!(expected = %tool_invocation_id, actual = %output.tool_invocation_id, "tool output response referenced a different tool");
        return Err(AppError::ExternalService(
            "Intelligence response referenced a different tool".into(),
        ));
    }
    Ok(Json(output))
}

/// Lists a page of delegations for a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Cursor and limit are
/// validated (`1..=100`), and every delegation is verified to reference the run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `query` - Optional cursor and page size.
///
/// # Returns
/// A page of delegations.
///
/// # Errors
/// Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/delegations",
    tag = "workflows",
    params(("run_id" = String, Path), RunItemsQuery),
    responses(
        (status = 200, description = "Delegations in this run", body = DelegationsPageResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_delegations(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
    Query(query): Query<RunItemsQuery>,
) -> Result<Json<DelegationsPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let cursor = validate_collection_cursor(query.cursor)?;
    let page = state
        .grpc_client
        .list_delegations(
            &owned.run_id.0,
            cursor,
            normalize_collection_limit(query.limit)?,
        )
        .await?;
    for delegation in &page.items {
        ensure_same_run(&owned, &delegation.run_id)?;
    }
    Ok(Json(page))
}

/// Lists a page of artifacts produced by a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Cursor and limit are
/// validated (`1..=100`), and every artifact is verified to reference the run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
/// * `query` - Optional cursor and page size.
///
/// # Returns
/// A page of artifacts.
///
/// # Errors
/// Returns [`AppError::Validation`] for bad cursor/limit, [`AppError::NotFound`] when
/// unauthorized/unknown, and [`AppError::ExternalService`] on run mismatch.
#[utoipa::path(
    get,
    path = "/api/v1/workflows/runs/{run_id}/artifacts",
    tag = "workflows",
    params(("run_id" = String, Path), RunItemsQuery),
    responses(
        (status = 200, description = "Artifacts produced by this run", body = ArtifactsPageResponse),
        (status = 404, description = "Unknown run or not owned by caller"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn get_workflow_run_artifacts(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
    Query(query): Query<RunItemsQuery>,
) -> Result<Json<ArtifactsPageResponse>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let cursor = validate_collection_cursor(query.cursor)?;
    let page = state
        .grpc_client
        .list_artifacts(
            &owned.run_id.0,
            cursor,
            normalize_collection_limit(query.limit)?,
        )
        .await?;
    for artifact in &page.items {
        ensure_same_run(&owned, &artifact.run_id)?;
    }
    Ok(Json(page))
}

/// Requests cancellation of a run owned by the caller.
///
/// Requires authentication and run ownership authorization. Idempotent: cancelling an
/// already-cancelled run returns its current state. The returned run is verified to
/// reference the authorized run.
///
/// # Arguments
/// * `state` - Application state providing the workflow service and gRPC client.
/// * `auth_user` - Authenticated caller.
/// * `run_id` - Run id from the path.
///
/// # Returns
/// The run state after cancellation.
///
/// # Errors
/// Returns [`AppError::NotFound`] when unauthorized/unknown (nothing is forwarded
/// upstream) and [`AppError::ExternalService`] on contract mismatch.
#[utoipa::path(
    post,
    path = "/api/v1/workflows/runs/{run_id}/cancel",
    tag = "workflows",
    params(("run_id" = String, Path)),
    responses(
        (status = 200, description = "Run after cancellation (idempotent)", body = WorkflowRun),
        (status = 404, description = "Unknown run or not owned by caller; nothing is forwarded upstream"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn cancel_workflow_run(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
) -> Result<Json<WorkflowRun>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let run: WorkflowRun = state.grpc_client.cancel_run(&owned.run_id.0).await?;
    ensure_same_run(&owned, &run.id)?;
    Ok(Json(run))
}

/// Permanently deletes a workflow run owned by the caller.
#[utoipa::path(
    delete,
    path = "/api/v1/workflows/runs/{run_id}",
    tag = "workflows",
    params(("run_id" = String, Path)),
    responses(
        (status = 200, description = "Run deleted"),
        (status = 404, description = "Unknown run or not owned by caller; nothing is forwarded upstream"),
        (status = 502, description = "Intelligence response did not match contract")
    )
)]
pub async fn delete_workflow_run(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(run_id): Path<String>,
) -> Result<Json<serde_json::Value>, AppError> {
    let owned = authorize(&state, &auth_user, &run_id).await?;
    let res = state.grpc_client.delete_run(&owned.run_id.0).await?;
    Ok(Json(res))
}
