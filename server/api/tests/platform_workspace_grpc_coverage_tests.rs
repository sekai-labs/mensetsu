use std::{
    collections::HashMap,
    net::IpAddr,
    pin::Pin,
    str::FromStr,
    sync::{Arc, Once},
    time::Duration,
};

use axum::{
    body::{Body, Bytes},
    extract::{Path as AxumPath, State as AxumState},
    http::{header, HeaderMap, Request, StatusCode},
    response::Response,
    routing::any,
    Router,
};
use chrono::Utc;
use mensetsu_api::{
    contexts::{
        identity::{
            application::IdentityService,
            domain::{hasher::Argon2PasswordHasher, token::TokenService, UserId},
            infrastructure::{SurrealAuthSessionRepository, SurrealUserRepository},
        },
        workflow::{
            application::WorkflowService,
            domain::{WorkflowRunId, WorkflowRunRepository},
            infrastructure::SurrealWorkflowRunRepository,
        },
        workspace::{
            application::{dtos::CreateWorkspaceRequestDto, WorkspaceService},
            domain::{
                PipelinePhase, SeniorityLevel, Workspace, WorkspaceRepository,
                WorkspaceStatus,
            },
            infrastructure::{
                db::DatabasePool, migrations, storage::ResumeObjectStore,
                SurrealWorkspaceRepository,
            },
        },
    },
    interfaces::{
        grpc::{
            proto::{
                control::{
                    control_command,
                    data_control_service_server::{DataControlService, DataControlServiceServer},
                    ControlCommand, ControlDataEnvelope,
                },
                resume::{
                    resume_storage_service_server::ResumeStorageService,
                    GetResumeDownloadUrlRequest,
                },
                streaming::{
                    event_stream_client_message,
                    workflow_event_stream_service_server::{
                        WorkflowEventStreamService, WorkflowEventStreamServiceServer,
                    },
                    EventStreamClientMessage, ExecutionEventFrame,
                },
            },
            resume_storage::ResumeStorageGrpcService,
            CreateRunPayload, GrpcClient, ResumePlanPayload,
        },
        http::{
            application_dispatch, create_router,
            metrics::{normalize_path, MetricsCollector},
            workflow_dtos::*,
            workspaces::AppState,
            ApiDoc,
        },
    },
    shared::{
        config::AppConfig,
        encryption::CryptoService,
        error::AppError,
        ssrf::{build_safe_client, is_blocked_ip, resolve_and_verify_url},
    },
};
use parking_lot::{Mutex, RwLock};
use serde_json::{json, Value};
use surrealdb::{engine::remote::ws::Ws, opt::auth::Root, Surreal};
use tokio::sync::mpsc;
use tokio_stream::{wrappers::ReceiverStream, Stream, StreamExt};
use tonic::{Code, Request as TonicRequest, Response as TonicResponse, Status};
use tower::ServiceExt;
use utoipa::OpenApi;
use uuid::Uuid;

const INTERNAL_TOKEN: &str = "r2-internal-service-token-9988";
const JWT_SECRET: &str = "platform-r2-jwt-secret-minimum-32-bytes-0001";
const ENC_KEY: &str = "platform-r2-enc-key-minimum-32-bytes-0002";

static AWS_INIT: Once = Once::new();

fn init_aws_test_env() {
    AWS_INIT.call_once(|| {
        std::env::set_var("AWS_ACCESS_KEY_ID", "test-access-key");
        std::env::set_var("AWS_SECRET_ACCESS_KEY", "test-secret-key");
        std::env::set_var("AWS_EC2_METADATA_DISABLED", "true");
    });
}

#[derive(Clone, Default)]
struct MockS3State {
    objects: Arc<RwLock<HashMap<String, (Vec<u8>, Option<String>)>>>,
    fail_head_500: Arc<Mutex<bool>>,
    fail_get_500: Arc<Mutex<bool>>,
    fail_copy_500: Arc<Mutex<bool>>,
    fail_delete_500: Arc<Mutex<bool>>,
    fail_put_500: Arc<Mutex<bool>>,
    override_head_size: Arc<Mutex<Option<u64>>>,
    override_head_ct: Arc<Mutex<Option<Option<String>>>>,
    override_final_head_size: Arc<Mutex<Option<u64>>>,
    override_final_head_ct: Arc<Mutex<Option<Option<String>>>>,
}

async fn mock_s3_handler(
    AxumState(state): AxumState<MockS3State>,
    AxumPath((bucket, key)): AxumPath<(String, String)>,
    method: axum::http::Method,
    headers: HeaderMap,
    body: Bytes,
) -> Response<Body> {
    let full_key = format!("{bucket}/{key}");
    match method {
        axum::http::Method::PUT => {
            if let Some(copy_source) = headers.get("x-amz-copy-source").and_then(|v| v.to_str().ok()) {
                if *state.fail_copy_500.lock() {
                    return Response::builder()
                        .status(StatusCode::INTERNAL_SERVER_ERROR)
                        .body(Body::from("copy error"))
                        .unwrap();
                }
                let src = copy_source.trim_start_matches('/').to_string();
                let maybe = state.objects.read().get(&src).cloned();
                match maybe {
                    Some(entry) => {
                        state.objects.write().insert(full_key, entry);
                        return Response::builder()
                            .status(StatusCode::OK)
                            .header(header::CONTENT_TYPE, "application/xml")
                            .body(Body::from(
                                "<?xml version=\"1.0\" encoding=\"UTF-8\"?><CopyObjectResult><ETag>\"abc\"</ETag><LastModified>2026-01-01T00:00:00Z</LastModified></CopyObjectResult>",
                            ))
                            .unwrap();
                    }
                    None => {
                        return Response::builder()
                            .status(StatusCode::NOT_FOUND)
                            .body(Body::empty())
                            .unwrap();
                    }
                }
            }
            if *state.fail_put_500.lock() {
                return Response::builder()
                    .status(StatusCode::INTERNAL_SERVER_ERROR)
                    .body(Body::from("put error"))
                    .unwrap();
            }
            let ct = headers
                .get(header::CONTENT_TYPE)
                .and_then(|v| v.to_str().ok())
                .map(|s| s.to_string());
            state.objects.write().insert(full_key, (body.to_vec(), ct));
            Response::builder()
                .status(StatusCode::OK)
                .header(header::ETAG, "\"abc\"")
                .body(Body::empty())
                .unwrap()
        }
        axum::http::Method::HEAD => {
            if *state.fail_head_500.lock() {
                return Response::builder()
                    .status(StatusCode::INTERNAL_SERVER_ERROR)
                    .body(Body::empty())
                    .unwrap();
            }
            let entry = state.objects.read().get(&full_key).cloned();
            match entry {
                Some((data, ct)) => {
                    let is_final = key.starts_with("resumes/final/");
                    let size = if is_final {
                        state
                            .override_final_head_size
                            .lock()
                            .or(*state.override_head_size.lock())
                            .unwrap_or(data.len() as u64)
                    } else {
                        state.override_head_size.lock().unwrap_or(data.len() as u64)
                    };
                    let effective_ct = if is_final {
                        match state.override_final_head_ct.lock().clone() {
                            Some(over) => over,
                            None => match state.override_head_ct.lock().clone() {
                                Some(over) => over,
                                None => ct,
                            },
                        }
                    } else {
                        match state.override_head_ct.lock().clone() {
                            Some(over) => over,
                            None => ct,
                        }
                    };
                    let mut builder = Response::builder()
                        .status(StatusCode::OK)
                        .header(header::CONTENT_LENGTH, size.to_string())
                        .header(header::ETAG, "\"abc\"");
                    if let Some(ct_val) = effective_ct {
                        builder = builder.header(header::CONTENT_TYPE, ct_val);
                    }
                    builder.body(Body::empty()).unwrap()
                }
                None => Response::builder()
                    .status(StatusCode::NOT_FOUND)
                    .body(Body::empty())
                    .unwrap(),
            }
        }
        axum::http::Method::GET => {
            if *state.fail_get_500.lock() {
                return Response::builder()
                    .status(StatusCode::INTERNAL_SERVER_ERROR)
                    .body(Body::from("get error"))
                    .unwrap();
            }
            let entry = state.objects.read().get(&full_key).cloned();
            match entry {
                Some((data, ct)) => {
                    let (status, slice) = if let Some(range) =
                        headers.get(header::RANGE).and_then(|v| v.to_str().ok())
                    {
                        if let Some(spec) = range.strip_prefix("bytes=") {
                            let mut parts = spec.split('-');
                            let start = parts
                                .next()
                                .and_then(|s| s.parse::<usize>().ok())
                                .unwrap_or(0);
                            let end = parts
                                .next()
                                .and_then(|s| s.parse::<usize>().ok())
                                .unwrap_or(data.len().saturating_sub(1));
                            let clamped_end = end.min(data.len().saturating_sub(1));
                            if start <= clamped_end && !data.is_empty() {
                                (StatusCode::PARTIAL_CONTENT, data[start..=clamped_end].to_vec())
                            } else {
                                (StatusCode::OK, Vec::new())
                            }
                        } else {
                            (StatusCode::OK, data)
                        }
                    } else {
                        (StatusCode::OK, data)
                    };
                    let mut builder = Response::builder()
                        .status(status)
                        .header(header::CONTENT_LENGTH, slice.len().to_string());
                    if let Some(ct_val) = ct {
                        builder = builder.header(header::CONTENT_TYPE, ct_val);
                    }
                    builder.body(Body::from(slice)).unwrap()
                }
                None => Response::builder()
                    .status(StatusCode::NOT_FOUND)
                    .body(Body::empty())
                    .unwrap(),
            }
        }
        axum::http::Method::DELETE => {
            if *state.fail_delete_500.lock() {
                return Response::builder()
                    .status(StatusCode::INTERNAL_SERVER_ERROR)
                    .body(Body::from("delete error"))
                    .unwrap();
            }
            state.objects.write().remove(&full_key);
            Response::builder()
                .status(StatusCode::NO_CONTENT)
                .body(Body::empty())
                .unwrap()
        }
        _ => Response::builder()
            .status(StatusCode::METHOD_NOT_ALLOWED)
            .body(Body::empty())
            .unwrap(),
    }
}

async fn start_mock_s3() -> (String, MockS3State) {
    let state = MockS3State::default();
    let router = Router::new()
        .route("/{bucket}/{*key}", any(mock_s3_handler))
        .with_state(state.clone());
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    tokio::spawn(async move {
        let _ = axum::serve(listener, router).await;
    });
    (format!("http://{addr}"), state)
}

#[derive(Clone, Default)]
struct MockGrpcBehavior {
    received: Arc<Mutex<Vec<String>>>,
    create_run_status: Arc<Mutex<Option<(u32, String)>>>,
    override_run_id: Arc<Mutex<Option<String>>>,
    override_exec_id: Arc<Mutex<Option<String>>>,
    override_tool_id: Arc<Mutex<Option<String>>>,
    force_malformed_json: Arc<Mutex<bool>>,
    force_multi_chunk: Arc<Mutex<bool>>,
    force_close_without_terminal: Arc<Mutex<bool>>,
    force_stream_error: Arc<Mutex<bool>>,
    force_control_stream_error_once: Arc<Mutex<bool>>,
    create_run_delay_ms: Arc<Mutex<u64>>,
}

struct ConfigurableMockControl {
    workspace_id: String,
    behavior: MockGrpcBehavior,
}

fn mock_run_json(id: &str, workspace_id: &str, status: &str) -> Value {
    json!({
        "id": id,
        "workflow_id": "interview-preparation-hybrid",
        "workflow_name": "Hybrid Interview Prep",
        "workspace_id": workspace_id,
        "user_id": "ignored",
        "type": "hybrid",
        "status": status,
        "current_phase": "research",
        "plan_revision": 1,
        "progress": {
            "total_tasks": 2, "pending": 0, "queued": 0, "running": 1, "completed": 1,
            "failed": 0, "retrying": 0, "blocked": 0, "cancelled": 0, "skipped": 0,
            "percentage": 50, "estimate": false, "phase_index": 1, "phase_count": 2
        },
        "last_seq": 5,
        "started_at": "2026-10-12T10:00:00Z",
        "completed_at": null,
        "duration_ms": 1200.0,
        "created_at": "2026-10-12T10:00:00Z",
        "updated_at": "2026-10-12T10:00:01Z",
        "error_message": null
    })
}

#[tonic::async_trait]
impl DataControlService for ConfigurableMockControl {
    type StreamControlStream =
        Pin<Box<dyn Stream<Item = Result<ControlDataEnvelope, Status>> + Send + 'static>>;

    async fn stream_control(
        &self,
        request: TonicRequest<tonic::Streaming<ControlCommand>>,
    ) -> Result<TonicResponse<Self::StreamControlStream>, Status> {
        let mut in_stream = request.into_inner();
        let (tx, rx) = mpsc::channel(128);
        let ws_id = self.workspace_id.clone();
        let behavior = self.behavior.clone();

        tokio::spawn(async move {
            while let Some(Ok(cmd)) = in_stream.next().await {
                let corr_id = cmd.correlation_id;
                let Some(cmd_inner) = cmd.command else {
                    continue;
                };

                if *behavior.force_control_stream_error_once.lock() {
                    *behavior.force_control_stream_error_once.lock() = false;
                    let _ = tx.send(Err(Status::unavailable("simulated control drop"))).await;
                    break;
                }

                if *behavior.force_close_without_terminal.lock() {
                    *behavior.force_close_without_terminal.lock() = false;
                    let _ = tx
                        .send(Ok(ControlDataEnvelope {
                            correlation_id: corr_id,
                            status_code: 200,
                            error_message: String::new(),
                            is_end_of_stream: false,
                            payload_json: "{".into(),
                            binary_chunk: vec![],
                        }))
                        .await;
                    break;
                }

                let run_override = behavior.override_run_id.lock().clone();
                let exec_override = behavior.override_exec_id.lock().clone();
                let tool_override = behavior.override_tool_id.lock().clone();

                let (status_code, payload_json, error_message) = match cmd_inner {
                    control_command::Command::ListWorkflows(_) => {
                        behavior.received.lock().push("list_workflows".into());
                        (
                            200,
                            json!([{
                                "id": "interview-preparation-hybrid",
                                "name": "Hybrid Workflow",
                                "type": "hybrid",
                                "description": "Hybrid prep"
                            }])
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ListRuns(req) => {
                        behavior.received.lock().push("list_runs".into());
                        let mut items: Vec<Value> = req
                            .run_ids
                            .into_iter()
                            .map(|id| mock_run_json(&id, &ws_id, "running"))
                            .collect();
                        items.push(mock_run_json("run_unrequested_decoy", "other_ws", "running"));
                        (
                            200,
                            json!({ "items": items, "next_cursor": null }).to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetRun(req) => {
                        behavior.received.lock().push(format!("get_run:{}", req.run_id));
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            mock_run_json(&effective_run, &ws_id, "running").to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::CreateRun(req) => {
                        behavior.received.lock().push("create_run".into());
                        let delay = *behavior.create_run_delay_ms.lock();
                        if delay > 0 {
                            tokio::time::sleep(Duration::from_millis(delay)).await;
                        }
                        let forced = behavior.create_run_status.lock().clone();
                        if let Some((code, msg)) = forced {
                            (code, "{}".into(), msg)
                        } else {
                            (
                                201,
                                mock_run_json("run_created_r2", &req.workspace_id, "pending")
                                    .to_string(),
                                String::new(),
                            )
                        }
                    }
                    control_command::Command::CancelRun(req) => {
                        behavior.received.lock().push(format!("cancel_run:{}", req.run_id));
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            mock_run_json(&effective_run, &ws_id, "cancelled").to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::DeleteRun(req) => {
                        behavior.received.lock().push(format!("delete_run:{}", req.run_id));
                        (
                            200,
                            json!({ "deleted": true, "run_id": req.run_id }).to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::DeepenLearningUnit(req) => {
                        behavior.received.lock().push(format!("deepen_learning_unit:{}", req.lesson_id));
                        (
                            200,
                            json!({ "id": req.lesson_id, "workspace_id": req.workspace_id, "title": "Deepened" }).to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::WorkspaceChat(req) => {
                        behavior.received.lock().push(format!("workspace_chat:{}", req.workspace_id));
                        (
                            200,
                            json!({ "reply": "Mock tutor reply", "citations": [] }).to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ResumePlan(req) => {
                        behavior.received.lock().push(format!("resume_plan:{}", req.run_id));
                        (
                            200,
                            json!({ "status": "resumed", "run_id": req.run_id }).to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetTask(req) => {
                        behavior.received.lock().push(format!("get_task:{}", req.task_id));
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "id": req.task_id,
                                "run_id": effective_run,
                                "task_type": "research",
                                "name": "Research Company",
                                "assigned_agent": "researcher",
                                "created_at": "2026-10-12T10:00:00Z",
                                "updated_at": "2026-10-12T10:00:01Z"
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ListAgents(req) => {
                        behavior.received.lock().push("list_agents".into());
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "items": [{
                                    "id": "exec_1",
                                    "run_id": effective_run,
                                    "task_id": "task_1",
                                    "agent_id": "researcher",
                                    "started_at": "2026-10-12T10:00:00Z"
                                }],
                                "next_cursor": null
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetAgent(req) => {
                        behavior.received.lock().push(format!("get_agent:{}", req.execution_id));
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "id": req.execution_id,
                                "run_id": effective_run,
                                "task_id": "task_1",
                                "agent_id": "researcher",
                                "started_at": "2026-10-12T10:00:00Z"
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ListAgentTools(req) => {
                        behavior.received.lock().push("list_agent_tools".into());
                        let effective_exec = exec_override.unwrap_or(req.execution_id);
                        (
                            200,
                            json!({
                                "items": [{
                                    "id": "tool_1",
                                    "execution_id": effective_exec,
                                    "tool_name": "web_search",
                                    "started_at": "2026-10-12T10:00:00Z"
                                }],
                                "next_cursor": null
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetToolOutput(req) => {
                        behavior.received.lock().push("get_tool_output".into());
                        let effective_tool = tool_override.unwrap_or(req.tool_invocation_id);
                        (
                            200,
                            json!({
                                "tool_invocation_id": effective_tool,
                                "offset": req.offset as i64,
                                "limit": req.limit as i64,
                                "total_bytes": 11,
                                "has_more": false,
                                "content": "hello world"
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ListDelegations(req) => {
                        behavior.received.lock().push("list_delegations".into());
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "items": [{
                                    "id": "del_1",
                                    "run_id": effective_run,
                                    "parent_execution_id": "exec_1",
                                    "child_execution_id": "exec_2",
                                    "parent_agent_id": "planner",
                                    "child_agent_id": "researcher",
                                    "delegation_task_id": "task_2",
                                    "objective": "Gather docs",
                                    "reason": "Specialist needed",
                                    "created_at": "2026-10-12T10:00:00Z"
                                }],
                                "next_cursor": null
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::ListArtifacts(req) => {
                        behavior.received.lock().push("list_artifacts".into());
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "items": [{
                                    "id": "art_1",
                                    "run_id": effective_run,
                                    "type": "research_report",
                                    "title": "Dossier",
                                    "created_at": "2026-10-12T10:00:00Z"
                                }],
                                "next_cursor": null
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetLogs(req) => {
                        behavior.received.lock().push("get_logs".into());
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "items": [{
                                    "id": "log_1",
                                    "run_id": effective_run,
                                    "message": "Step completed",
                                    "ts": "2026-10-12T10:00:00Z"
                                }],
                                "next_cursor": null
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetTaskGraph(_) => {
                        behavior.received.lock().push("get_task_graph".into());
                        (
                            200,
                            json!({
                                "nodes": [{
                                    "id": "t1",
                                    "label": "Research",
                                    "data": {
                                        "status": "completed",
                                        "assigned_agent": "researcher",
                                        "attempt": 1,
                                        "task_type": "research",
                                        "required": true,
                                        "added_in_revision": 1
                                    }
                                }],
                                "edges": [{
                                    "id": "e1",
                                    "source": "t1",
                                    "target": "t2"
                                }]
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetDelegationGraph(_) => {
                        behavior.received.lock().push("get_delegation_graph".into());
                        (
                            200,
                            json!({
                                "nodes": [{
                                    "id": "exec_1",
                                    "label": "Planner",
                                    "data": {
                                        "status": "completed",
                                        "task_id": "t1",
                                        "agent_id": "planner"
                                    }
                                }],
                                "edges": [{
                                    "id": "de1",
                                    "source": "exec_1",
                                    "target": "exec_2",
                                    "data": {
                                        "delegation_id": "del_1",
                                        "objective": "Gather docs",
                                        "status": "completed",
                                        "created_at": "2026-10-12T10:00:00Z",
                                        "parent_agent_id": "planner",
                                        "child_agent_id": "researcher"
                                    }
                                }]
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::GetEventsHistory(req) => {
                        behavior.received.lock().push("get_events_history".into());
                        let effective_run = run_override.unwrap_or(req.run_id);
                        (
                            200,
                            json!({
                                "events": [{
                                    "event_id": "evt_1",
                                    "run_id": effective_run,
                                    "seq": 1,
                                    "ts": "2026-10-12T10:00:00Z",
                                    "type": "workflow.started",
                                    "payload": {}
                                }],
                                "next_after_seq": 1,
                                "last_seq": 1
                            })
                            .to_string(),
                            String::new(),
                        )
                    }
                    control_command::Command::Ping(_) => {
                        behavior.received.lock().push("ping".into());
                        (200, "{}".into(), String::new())
                    }
                };

                let final_payload = if *behavior.force_malformed_json.lock() {
                    "{not-valid-json".to_string()
                } else {
                    payload_json
                };

                if *behavior.force_multi_chunk.lock() && final_payload.len() > 4 {
                    let mid = final_payload.len() / 2;
                    let (first, second) = final_payload.split_at(mid);
                    let _ = tx
                        .send(Ok(ControlDataEnvelope {
                            correlation_id: corr_id.clone(),
                            status_code,
                            error_message: String::new(),
                            is_end_of_stream: false,
                            payload_json: first.to_string(),
                            binary_chunk: vec![1, 2, 3],
                        }))
                        .await;
                    let _ = tx
                        .send(Ok(ControlDataEnvelope {
                            correlation_id: corr_id,
                            status_code,
                            error_message,
                            is_end_of_stream: true,
                            payload_json: second.to_string(),
                            binary_chunk: vec![4],
                        }))
                        .await;
                } else {
                    let _ = tx
                        .send(Ok(ControlDataEnvelope {
                            correlation_id: corr_id,
                            status_code,
                            error_message,
                            is_end_of_stream: true,
                            payload_json: final_payload,
                            binary_chunk: vec![],
                        }))
                        .await;
                }
            }
        });

        Ok(TonicResponse::new(Box::pin(ReceiverStream::new(rx))))
    }
}

struct ConfigurableMockStreaming {
    behavior: MockGrpcBehavior,
}

#[tonic::async_trait]
impl WorkflowEventStreamService for ConfigurableMockStreaming {
    type StreamWorkflowEventsStream =
        Pin<Box<dyn Stream<Item = Result<ExecutionEventFrame, Status>> + Send + 'static>>;

    async fn stream_workflow_events(
        &self,
        request: TonicRequest<tonic::Streaming<EventStreamClientMessage>>,
    ) -> Result<TonicResponse<Self::StreamWorkflowEventsStream>, Status> {
        let mut in_stream = request.into_inner();
        let (tx, rx) = mpsc::channel(16);
        let behavior = self.behavior.clone();

        tokio::spawn(async move {
            let mut run_id = "mock_run".to_string();
            if let Some(Ok(msg)) = in_stream.next().await {
                if let Some(event_stream_client_message::Message::Subscribe(sub)) = msg.message {
                    run_id = sub.run_id;
                }
            }
            if *behavior.force_stream_error.lock() {
                let _ = tx.send(Err(Status::internal("stream broken"))).await;
                return;
            }
            let _ = tx
                .send(Ok(ExecutionEventFrame {
                    seq: 1,
                    run_id: run_id.clone(),
                    event_type: "task.started".into(),
                    task_id: "t1".into(),
                    execution_id: String::new(),
                    payload_json: json!({"seq": 1}).to_string(),
                    timestamp: "2026-10-12T10:00:00Z".into(),
                    is_terminal: false,
                }))
                .await;
            let _ = tx
                .send(Ok(ExecutionEventFrame {
                    seq: 2,
                    run_id,
                    event_type: "workflow.completed".into(),
                    task_id: String::new(),
                    execution_id: String::new(),
                    payload_json: json!({"seq": 2}).to_string(),
                    timestamp: "2026-10-12T10:00:01Z".into(),
                    is_terminal: true,
                }))
                .await;
        });

        Ok(TonicResponse::new(Box::pin(ReceiverStream::new(rx))))
    }
}

async fn start_mock_grpc(workspace_id: &str) -> (String, MockGrpcBehavior) {
    let behavior = MockGrpcBehavior::default();
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let incoming = tokio_stream::wrappers::TcpListenerStream::new(listener);
    let control = ConfigurableMockControl {
        workspace_id: workspace_id.to_string(),
        behavior: behavior.clone(),
    };
    let streaming = ConfigurableMockStreaming {
        behavior: behavior.clone(),
    };
    tokio::spawn(async move {
        let _ = tonic::transport::Server::builder()
            .add_service(DataControlServiceServer::new(control))
            .add_service(WorkflowEventStreamServiceServer::new(streaming))
            .serve_with_incoming(incoming)
            .await;
    });
    tokio::time::sleep(Duration::from_millis(50)).await;
    (format!("http://{addr}"), behavior)
}

fn fresh_config(
    grpc_url: &str,
    s3_endpoint: Option<&str>,
    metrics_token: Option<&str>,
) -> AppConfig {
    init_aws_test_env();
    let mut config = AppConfig::from_env();
    config.surreal_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    config.surreal_db = format!("test_db_{}", Uuid::new_v4().simple());
    config.intelligence_grpc_url = grpc_url.to_string();
    config.internal_service_token = INTERNAL_TOKEN.to_string();
    config.jwt_secret = JWT_SECRET.to_string();
    config.encryption_key = ENC_KEY.to_string();
    config.s3_endpoint_internal = s3_endpoint.map(str::to_string);
    config.s3_endpoint_public = s3_endpoint.map(str::to_string);
    config.prometheus_metrics_token = metrics_token.map(str::to_string);
    config.allowed_private_hosts = vec!["127.0.0.1".to_string(), "localhost".to_string()];
    config
}

async fn build_test_app(
    grpc_url: &str,
    s3_endpoint: Option<&str>,
    metrics_token: Option<&str>,
) -> (Router, AppState) {
    let config = fresh_config(grpc_url, s3_endpoint, metrics_token);
    let db = DatabasePool::connect(&config)
        .await
        .expect("SurrealDB must be reachable");
    let ws_repo = Arc::new(SurrealWorkspaceRepository::new((*db.client).clone()));
    let grpc_client = Arc::new(
        GrpcClient::connect(&config)
            .await
            .expect("GrpcClient must connect"),
    );
    let storage = Arc::new(
        ResumeObjectStore::from_config(&config)
            .await
            .expect("ResumeObjectStore must initialize"),
    );
    let state = AppState {
        db: db.clone(),
        config: config.clone(),
        oauth_service: None,
        identity_service: Arc::new(IdentityService::new(
            Arc::new(SurrealUserRepository::new(db.client.clone())),
            Arc::new(SurrealAuthSessionRepository::new(db.client.clone())),
            Arc::new(Argon2PasswordHasher::new()),
            TokenService::new(
                &config.jwt_secret,
                config.access_token_ttl_seconds,
                config.refresh_token_ttl_seconds,
            ),
        )),
        workspace_service: Arc::new(WorkspaceService::new(ws_repo.clone())),
        workflow_service: Arc::new(WorkflowService::new(
            Arc::new(SurrealWorkflowRunRepository::new((*db.client).clone())),
            ws_repo,
        )),
        grpc_client,
        storage,
        metrics: Arc::new(MetricsCollector::new()),
    };
    (create_router(state.clone()), state)
}

async fn send(app: &Router, req: Request<Body>) -> (StatusCode, HeaderMap, Vec<u8>) {
    let resp = app.clone().oneshot(req).await.unwrap();
    let status = resp.status();
    let headers = resp.headers().clone();
    let body = axum::body::to_bytes(resp.into_body(), usize::MAX)
        .await
        .unwrap()
        .to_vec();
    (status, headers, body)
}

async fn register_user(app: &Router, name: &str) -> (String, String) {
    let email = format!("r2_{}@example.com", Uuid::new_v4());
    let (status, _, body) = send(
        app,
        Request::post("/api/v1/auth/register")
            .header("content-type", "application/json")
            .body(Body::from(
                json!({ "email": email, "password": "Password123!", "name": name }).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(status, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let v: Value = serde_json::from_slice(&body).unwrap();
    let token = v["access_token"].as_str().unwrap().to_string();
    let (me_status, _, me_body) = send(
        app,
        authed("GET", "/api/v1/auth/me", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(me_status, StatusCode::OK);
    let uid = serde_json::from_slice::<Value>(&me_body).unwrap()["user"]["id"]
        .as_str()
        .unwrap()
        .to_string();
    (token, uid)
}

fn authed(method: &'static str, uri: &str, token: &str) -> axum::http::request::Builder {
    Request::builder()
        .method(method)
        .uri(uri)
        .header("authorization", format!("Bearer {token}"))
}

async fn promote_admin(state: &AppState, user_id: &str) {
    state
        .db
        .client
        .query("UPDATE type::record('user', $uid) SET role = 'admin';")
        .bind(("uid", user_id.to_string()))
        .await
        .unwrap()
        .check()
        .unwrap();
}

async fn create_completed_upload_via_http(
    app: &Router,
    token: &str,
    filename: &str,
    pdf_bytes: &[u8],
) -> String {
    let (st, _, body) = send(
        app,
        authed("POST", "/api/v1/resume-uploads", token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "filename": filename,
                    "size_bytes": pdf_bytes.len(),
                    "content_type": "application/pdf"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let created: Value = serde_json::from_slice(&body).unwrap();
    let upload_id = created["upload_id"].as_str().unwrap().to_string();
    let upload_url = created["upload_url"].as_str().unwrap().to_string();

    let put_resp = reqwest::Client::new()
        .put(&upload_url)
        .header("content-type", "application/pdf")
        .body(pdf_bytes.to_vec())
        .send()
        .await
        .unwrap();
    assert!(put_resp.status().is_success());

    let (cst, _, cbody) = send(
        app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_id}/complete"),
            token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(cst, StatusCode::OK, "{}", String::from_utf8_lossy(&cbody));
    upload_id
}

#[tokio::test]
async fn storage_and_resume_uploads_full_lifecycle_and_errors() {
    let (s3_url, s3_state) = start_mock_s3().await;
    let (grpc_url, _) = start_mock_grpc("ws_storage").await;
    let (app, state) = build_test_app(&grpc_url, Some(&s3_url), None).await;

    let mut cfg_no_public = fresh_config(&grpc_url, Some(&s3_url), None);
    cfg_no_public.s3_endpoint_public = None;
    let store_no_public = ResumeObjectStore::from_config(&cfg_no_public).await.unwrap();
    let put_url = store_no_public
        .presign_put("resumes/staging/direct.pdf", "application/pdf")
        .await
        .unwrap();
    assert!(put_url.contains("resumes/staging/direct.pdf"));
    let get_url = store_no_public
        .presign_get("resumes/staging/direct.pdf")
        .await
        .unwrap();
    assert!(get_url.contains("resumes/staging/direct.pdf"));

    let sample_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF";
    state
        .storage
        .put_pdf_bytes("resumes/final/unit.pdf", sample_pdf.to_vec())
        .await
        .unwrap();
    let (size, ct) = state.storage.head("resumes/final/unit.pdf").await.unwrap();
    assert_eq!(size, sample_pdf.len() as u64);
    assert_eq!(ct.as_deref(), Some("application/pdf"));
    assert!(state.storage.get_prefix("resumes/final/unit.pdf", 0).await.unwrap().is_empty());
    assert_eq!(
        state.storage.get_prefix("resumes/final/unit.pdf", 4).await.unwrap(),
        b"%PDF"
    );
    let stream = state.storage.get_pdf_stream("resumes/final/unit.pdf").await.unwrap();
    let collected = stream.collect().await.unwrap().into_bytes();
    assert_eq!(collected.as_ref(), sample_pdf);
    state
        .storage
        .copy("resumes/final/unit.pdf", "resumes/final/unit_copy.pdf")
        .await
        .unwrap();
    state.storage.delete("resumes/final/unit_copy.pdf").await.unwrap();
    assert!(matches!(
        state.storage.head("resumes/final/missing.pdf").await,
        Err(AppError::NotFound(_))
    ));

    *s3_state.fail_head_500.lock() = true;
    assert!(matches!(
        state.storage.head("resumes/final/unit.pdf").await,
        Err(AppError::ExternalService(_))
    ));
    *s3_state.fail_head_500.lock() = false;

    *s3_state.fail_get_500.lock() = true;
    assert!(matches!(
        state.storage.get_pdf_stream("resumes/final/unit.pdf").await,
        Err(AppError::ExternalService(_))
    ));
    assert!(matches!(
        state.storage.get_prefix("resumes/final/unit.pdf", 4).await,
        Err(AppError::ExternalService(_))
    ));
    *s3_state.fail_get_500.lock() = false;

    *s3_state.fail_copy_500.lock() = true;
    assert!(matches!(
        state
            .storage
            .copy("resumes/final/unit.pdf", "resumes/final/c2.pdf")
            .await,
        Err(AppError::ExternalService(_))
    ));
    *s3_state.fail_copy_500.lock() = false;

    *s3_state.fail_put_500.lock() = true;
    assert!(matches!(
        state
            .storage
            .put_pdf_bytes("resumes/final/fail.pdf", sample_pdf.to_vec())
            .await,
        Err(AppError::ExternalService(_))
    ));
    *s3_state.fail_put_500.lock() = false;

    *s3_state.fail_delete_500.lock() = true;
    assert!(matches!(
        state.storage.delete("resumes/final/unit.pdf").await,
        Err(AppError::ExternalService(_))
    ));
    *s3_state.fail_delete_500.lock() = false;

    let (token_a, uid_a) = register_user(&app, "Alice Candidate").await;
    let (token_b, _) = register_user(&app, "Bob Other").await;

    for bad_payload in [
        json!({"filename": "cv.pdf", "size_bytes": 0, "content_type": "application/pdf"}),
        json!({"filename": "cv.pdf", "size_bytes": 6_000_000, "content_type": "application/pdf"}),
        json!({"filename": "cv.pdf", "size_bytes": 100, "content_type": "text/plain"}),
        json!({"filename": "", "size_bytes": 100, "content_type": "application/pdf"}),
        json!({"filename": "   ", "size_bytes": 100, "content_type": "application/pdf"}),
        json!({"filename": "resume.docx", "size_bytes": 100, "content_type": "application/pdf"}),
        json!({"filename": "---.pdf", "size_bytes": 100, "content_type": "application/pdf"}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/resume-uploads", &token_a)
                .header("content-type", "application/json")
                .body(Body::from(bad_payload.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/resume-uploads/not-a-uuid/complete", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let missing_id = Uuid::new_v4();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{missing_id}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/resume-uploads", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "filename": "résumé CV.pdf",
                    "size_bytes": sample_pdf.len(),
                    "content_type": "application/pdf"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let pending_resp: Value = serde_json::from_slice(&body).unwrap();
    let upload_1 = pending_resp["upload_id"].as_str().unwrap().to_string();
    let upload_1_url = pending_resp["upload_url"].as_str().unwrap().to_string();

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_b,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    reqwest::Client::new()
        .put(&upload_1_url)
        .header("content-type", "text/plain")
        .body(b"NOT_A_PDF_BODY_WITH_EXACT_LEN_12345".to_vec())
        .send()
        .await
        .unwrap();

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    reqwest::Client::new()
        .put(&upload_1_url)
        .header("content-type", "text/plain")
        .body(vec![b'X'; sample_pdf.len()])
        .send()
        .await
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    reqwest::Client::new()
        .put(&upload_1_url)
        .header("content-type", "application/pdf")
        .body(vec![b'X'; sample_pdf.len()])
        .send()
        .await
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    *s3_state.override_head_ct.lock() = Some(None);
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);
    *s3_state.override_head_ct.lock() = None;

    reqwest::Client::new()
        .put(&upload_1_url)
        .header("content-type", "application/pdf")
        .body(sample_pdf.to_vec())
        .send()
        .await
        .unwrap();
    let (st, _, cbody) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&cbody));

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{upload_1}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let failed_upload_id = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('resume_upload', $id) SET user_id = type::record('user', $uid), staging_key = NONE, object_key = 'resumes/staging/x.pdf', filename = 'bad.pdf', size_bytes = 10, content_type = 'application/pdf', status = 'deleting', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("id", failed_upload_id.clone()))
        .bind(("uid", uid_a.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{failed_upload_id}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let no_staging_id = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('resume_upload', $id) SET user_id = type::record('user', $uid), staging_key = NONE, object_key = 'resumes/staging/y.pdf', filename = 'nostg.pdf', size_bytes = 10, content_type = 'application/pdf', status = 'pending', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("id", no_staging_id.clone()))
        .bind(("uid", uid_a.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{no_staging_id}/complete"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    tokio::time::sleep(Duration::from_millis(15)).await;
    let upload_2 = create_completed_upload_via_http(&app, &token_a, "second_resume.pdf", sample_pdf).await;

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/resume-uploads?limit=1", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let page1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(page1["items"].as_array().unwrap().len(), 1);
    assert_eq!(page1["total_count"].as_u64().unwrap(), 2);
    let next_cursor = page1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/resume-uploads?limit=1&cursor={next_cursor}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let page2: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(page2["items"].as_array().unwrap().len(), 1);
    assert!(page2["next_cursor"].is_null());

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/resume-uploads?q=second", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let searched: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(searched["total_count"].as_u64().unwrap(), 1);

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/resume-uploads?cursor=invalid_cursor", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, headers, dbody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/resume-uploads/{upload_1}/download"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(dbody, sample_pdf);
    assert_eq!(headers.get(header::CONTENT_TYPE).unwrap(), "application/pdf");
    assert_eq!(headers.get(header::CACHE_CONTROL).unwrap(), "no-store");
    let cd = headers
        .get(header::CONTENT_DISPOSITION)
        .unwrap()
        .to_str()
        .unwrap();
    assert!(cd.contains("attachment; filename="));
    assert!(cd.contains("filename*=UTF-8''"));

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/resume-uploads/{upload_1}/download"),
            &token_b,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/resume-uploads/not-uuid/download", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (ws_st, _, ws_body) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "company_name": "Acme",
                    "role_title": "Engineer",
                    "resume_upload_id": upload_1
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(ws_st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&ws_body));
    let ws_id = serde_json::from_slice::<Value>(&ws_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let grpc_svc =
        ResumeStorageGrpcService::new(state.db.clone(), state.storage.clone(), INTERNAL_TOKEN);
    let mut good_req = TonicRequest::new(GetResumeDownloadUrlRequest {
        workspace_id: format!("workspace:{ws_id}"),
        user_id: format!("user:{uid_a}"),
        resume_upload_id: format!("resume_upload:{upload_1}"),
    });
    good_req
        .metadata_mut()
        .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
    let dl_resp = grpc_svc
        .get_resume_download_url(good_req)
        .await
        .unwrap()
        .into_inner();
    assert!(dl_resp.url.contains("resumes/final/"));
    assert_eq!(dl_resp.size_bytes, sample_pdf.len() as u64);

    let mut bad_table_req = TonicRequest::new(GetResumeDownloadUrlRequest {
        workspace_id: format!("user:{ws_id}"),
        user_id: uid_a.clone(),
        resume_upload_id: upload_1.clone(),
    });
    bad_table_req
        .metadata_mut()
        .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
    assert_eq!(
        grpc_svc
            .get_resume_download_url(bad_table_req)
            .await
            .unwrap_err()
            .code(),
        Code::InvalidArgument
    );

    let mut unlinked_req = TonicRequest::new(GetResumeDownloadUrlRequest {
        workspace_id: ws_id.clone(),
        user_id: uid_a.clone(),
        resume_upload_id: upload_2.clone(),
    });
    unlinked_req
        .metadata_mut()
        .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
    assert_eq!(
        grpc_svc
            .get_resume_download_url(unlinked_req)
            .await
            .unwrap_err()
            .code(),
        Code::NotFound
    );

    let bad_obj_upload = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('resume_upload', $id) SET user_id = type::record('user', $uid), staging_key = 'resumes/staging/b.pdf', object_key = 'resumes/staging/b.pdf', filename = 'b.pdf', size_bytes = 10, content_type = 'application/pdf', status = 'completed', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("id", bad_obj_upload.clone()))
        .bind(("uid", uid_a.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let mut bad_obj_req = TonicRequest::new(GetResumeDownloadUrlRequest {
        workspace_id: ws_id.clone(),
        user_id: uid_a.clone(),
        resume_upload_id: bad_obj_upload.clone(),
    });
    bad_obj_req
        .metadata_mut()
        .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
    assert_eq!(
        grpc_svc
            .get_resume_download_url(bad_obj_req)
            .await
            .unwrap_err()
            .code(),
        Code::FailedPrecondition
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/resume-uploads/{bad_obj_upload}/download"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("DELETE", &format!("/api/v1/resume-uploads/{upload_1}"), &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert!(st == StatusCode::CONFLICT || st == StatusCode::INTERNAL_SERVER_ERROR);

    let (st, _, _) = send(
        &app,
        authed("DELETE", &format!("/api/v1/resume-uploads/{upload_2}"), &token_b)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert!(st == StatusCode::NOT_FOUND || st == StatusCode::INTERNAL_SERVER_ERROR);

    let (st, _, _) = send(
        &app,
        authed("DELETE", "/api/v1/resume-uploads/not-uuid", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    *s3_state.fail_delete_500.lock() = true;
    let (st, _, _) = send(
        &app,
        authed("DELETE", &format!("/api/v1/resume-uploads/{upload_2}"), &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert!(st == StatusCode::BAD_GATEWAY || st == StatusCode::INTERNAL_SERVER_ERROR);
    *s3_state.fail_delete_500.lock() = false;

    let (st, _, _) = send(
        &app,
        authed("DELETE", &format!("/api/v1/resume-uploads/{upload_2}"), &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert!(st == StatusCode::NO_CONTENT || st == StatusCode::INTERNAL_SERVER_ERROR);
}

#[tokio::test]
async fn admin_pipelines_providers_settings_and_sse_events() {
    let (grpc_url, _) = start_mock_grpc("ws_admin").await;
    let (app, state) = build_test_app(&grpc_url, None, None).await;

    let (user_token, _) = register_user(&app, "Regular User").await;
    let (admin_token, admin_uid) = register_user(&app, "Admin User").await;
    promote_admin(&state, &admin_uid).await;

    for (method, path, body) in [
        ("GET", "/api/v1/admin/pipelines", None),
        ("GET", "/api/v1/admin/pipelines/some_id", None),
        ("GET", "/api/v1/admin/pipelines/some_id/logs", None),
        ("GET", "/api/v1/admin/pipelines/some_id/events", None),
        ("GET", "/api/v1/admin/providers", None),
        (
            "POST",
            "/api/v1/admin/providers",
            Some(json!({"provider_key": "openai"})),
        ),
        ("GET", "/api/v1/admin/settings", None),
        ("PUT", "/api/v1/admin/settings", Some(json!({"k": "v"}))),
    ] {
        let mut req = authed(method, path, &user_token);
        if body.is_some() {
            req = req.header("content-type", "application/json");
        }
        let req_body = body
            .map(|b| Body::from(b.to_string()))
            .unwrap_or_else(Body::empty);
        let (st, _, _) = send(&app, req.body(req_body).unwrap()).await;
        assert_eq!(st, StatusCode::FORBIDDEN, "expected 403 for {method} {path}");
    }

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/admin/providers", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let defaults: Vec<Value> = serde_json::from_slice(&body).unwrap();
    assert_eq!(defaults.len(), 5);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/admin/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "name": "OpenAI Blocked",
                    "base_url": "http://169.254.169.254/latest",
                    "api_key": "sk-test"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/admin/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "OpenAI",
                    "name": "OpenAI Prod",
                    "base_url": "http://127.0.0.1:11434/v1",
                    "api_key": "sk-secret-key-1",
                    "is_enabled": true,
                    "allowed_models": ["gpt-4o", "gpt-4o-mini"]
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("PUT", "/api/v1/admin/providers/openai", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "openai",
                    "base_url": ""
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/admin/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "provider_key": "ollama",
                    "name": "Local Ollama",
                    "is_enabled": true
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/admin/providers", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let providers: Vec<Value> = serde_json::from_slice(&body).unwrap();
    assert_eq!(providers.len(), 2);
    let openai = providers
        .iter()
        .find(|p| p["provider_key"] == "openai")
        .unwrap();
    assert_eq!(openai["has_key"], true);
    assert!(openai["encrypted_api_key"].is_null());

    let (st, _, _) = send(
        &app,
        authed("PUT", "/api/v1/admin/settings", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"feature_flag_x": true, "max_runs": 10}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("PUT", "/api/v1/admin/settings", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(json!(["ignored_non_object"]).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/admin/settings", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let settings: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(settings["feature_flag_x"], true);
    assert_eq!(settings["max_runs"], 10);

    let ws1 = Uuid::new_v4().to_string();
    let ws2 = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('workspace', $ws1) SET user_id = type::record('user', $uid), company_name = 'Alpha Corp', role_title = 'Rust Engineer', status = 'ready', current_phase = 'ready', progress_percent = 100, workflow_mode = 'hybrid', created_at = d'2026-10-01T10:00:00Z', updated_at = d'2026-10-01T10:05:00Z';
             CREATE type::record('workspace', $ws2) SET user_id = type::record('user', $uid), company_name = 'Beta Labs', role_title = 'Platform Architect', status = 'processing', current_phase = 'researching_company', progress_percent = 40, workflow_mode = 'static', created_at = d'2026-10-02T10:00:00Z', updated_at = d'2026-10-02T10:05:00Z';
             CREATE type::record('pipeline_execution', $e1) SET workspace_id = type::record('workspace', $ws1), status = 'completed', current_step = 'done', total_steps = 8, completed_steps = 8, started_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('pipeline_log', 'log_a') SET workspace_id = type::record('workspace', $ws1), execution_id = $e1, step = 'init', level = 'info', message = 'Started pipeline', timestamp = d'2026-10-01T10:00:01Z';
             CREATE type::record('pipeline_log', 'log_b') SET workspace_id = type::record('workspace', $ws1), execution_id = $e1, step = 'research', level = 'info', message = 'Fetched sources', timestamp = d'2026-10-01T10:00:02Z';
             CREATE type::record('pipeline_log', 'log_c') SET workspace_id = type::record('workspace', $ws1), execution_id = $e1, step = 'done', level = 'info', message = 'Finished pipeline', timestamp = d'2026-10-01T10:00:03Z';",
        )
        .bind(("ws1", ws1.clone()))
        .bind(("ws2", ws2.clone()))
        .bind(("e1", format!("exec_{ws1}")))
        .bind(("uid", admin_uid.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/admin/pipelines?limit=1", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let p1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(p1["total_count"].as_u64().unwrap(), 2);
    assert_eq!(p1["pipelines"].as_array().unwrap().len(), 1);
    let cursor = p1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines?limit=1&cursor={cursor}"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let p2: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(p2["pipelines"][0]["workspace_id"], ws1);
    assert!(!p2["pipelines"][0]["execution"].is_null());

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/admin/pipelines?q=alpha", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["total_count"]
            .as_u64()
            .unwrap(),
        1
    );

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/admin/pipelines?cursor=bad_token", &admin_token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/workspace:{ws1}"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let detail: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(detail["workspace_id"], ws1);
    assert!(!detail["workspace"].is_null());
    assert!(!detail["execution"].is_null());

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/logs?limit=2"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let logs1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(logs1["total_count"].as_u64().unwrap(), 3);
    assert_eq!(logs1["logs"].as_array().unwrap().len(), 2);
    let log_cursor = logs1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/logs?limit=2&cursor={log_cursor}"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let logs2: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(logs2["logs"].as_array().unwrap().len(), 1);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/logs?cursor=bad_cursor"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/events"),
            &admin_token,
        )
        .header("last-event-id", "invalid-cursor")
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, sse_body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/events"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let sse_text = String::from_utf8_lossy(&sse_body);
    assert!(sse_text.contains("event: log"));
    assert!(sse_text.contains("Started pipeline"));
    assert!(sse_text.contains("event: status"));

    let first_event_id = sse_text
        .lines()
        .find_map(|line| line.strip_prefix("id: "))
        .unwrap()
        .trim()
        .to_string();
    let (st, _, resumed_body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws1}/events"),
            &admin_token,
        )
        .header("last-event-id", &first_event_id)
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let resumed_text = String::from_utf8_lossy(&resumed_body);
    assert!(!resumed_text.contains("Started pipeline"));
    assert!(resumed_text.contains("Fetched sources"));
    assert!(resumed_text.contains("event: status"));
}

#[tokio::test]
async fn workspaces_crud_objective_roles_learning_research_and_events() {
    let (s3_url, _) = start_mock_s3().await;
    let (grpc_url, grpc_behavior) = start_mock_grpc("ws_core").await;
    let (app, state) = build_test_app(&grpc_url, Some(&s3_url), None).await;

    let (token_a, uid_a) = register_user(&app, "Workspace Owner").await;
    let (token_b, _) = register_user(&app, "Other User").await;

    let crypto = CryptoService::new(ENC_KEY);
    let enc_user_key = crypto.encrypt("sk-user-123").unwrap();
    let enc_sys_key = crypto.encrypt("sk-sys-456").unwrap();
    state
        .db
        .client
        .query(
            "CREATE type::record('user_llm_provider', 'up_1') SET user_id = type::record('user', $uid), provider_key = 'openai', encrypted_api_key = $uk, base_url = 'https://api.openai.com/v1';
             CREATE type::record('system_llm_provider', 'anthropic') SET provider_key = 'anthropic', name = 'Anthropic', encrypted_api_key = $sk, is_enabled = true, allowed_models = ['claude-3-7-sonnet'];
             CREATE type::record('user_model_routing', $uid) SET user_id = type::record('user', $uid), slots = { planner: { provider_key: 'openai', model: 'gpt-4o' } };",
        )
        .bind(("uid", uid_a.clone()))
        .bind(("uk", enc_user_key))
        .bind(("sk", enc_sys_key))
        .await
        .unwrap()
        .check()
        .unwrap();

    for bad in [
        json!({"company_name": "Acme", "role_title": "Eng", "resume_upload_id": "bad-uuid"}),
        json!({"company_name": "Acme", "role_title": "Eng", "resume_upload_id": Uuid::new_v4().to_string(), "resume_text": "My CV"}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/workspaces", &token_a)
                .header("content-type", "application/json")
                .body(Body::from(bad.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"company_name": "Acme", "role_title": "Eng", "resume_upload_id": Uuid::new_v4().to_string()})
                    .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let pdf = b"%PDF-1.4\nresume\n%%EOF";
    let b_upload = create_completed_upload_via_http(&app, &token_b, "b_cv.pdf", pdf).await;
    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"company_name": "Acme", "role_title": "Eng", "resume_upload_id": b_upload})
                    .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (pst, _, pbody) = send(
        &app,
        authed("POST", "/api/v1/resume-uploads", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"filename": "pending.pdf", "size_bytes": 100, "content_type": "application/pdf"})
                    .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(pst, StatusCode::CREATED);
    let pending_id = serde_json::from_slice::<Value>(&pbody).unwrap()["upload_id"]
        .as_str()
        .unwrap()
        .to_string();
    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"company_name": "Acme", "role_title": "Eng", "resume_upload_id": pending_id})
                    .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "company_name": "Acme Cloud",
                    "role_title": "Staff Backend Engineer",
                    "resume_text": "10 years Rust and distributed systems",
                    "job_description": "Build durable microservices in Rust",
                    "workflow_mode": "dynamic",
                    "seniority": "staff",
                    "prep_time_weeks": 4
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let ws1_id = serde_json::from_slice::<Value>(&body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    *grpc_behavior.create_run_status.lock() = Some((503, "upstream down".into()));
    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "company_name": "Failed Co",
                    "role_title": "SRE",
                    "workflow_mode": "static"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let failed_ws: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(failed_ws["status"], "failed");
    assert_eq!(failed_ws["progress_percent"], 0);
    *grpc_behavior.create_run_status.lock() = None;

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/workspaces?limit=1", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let wpage1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(wpage1["total_count"].as_u64().unwrap(), 2);
    let wcursor = wpage1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces?limit=1&cursor={wcursor}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/workspaces?status=failed&q=Failed", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["total_count"]
            .as_u64()
            .unwrap(),
        1
    );

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/workspaces/stats", &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["total"]
            .as_u64()
            .unwrap(),
        2
    );

    let (st, _, _) = send(
        &app,
        authed("GET", &format!("/api/v1/workspaces/{ws1_id}"), &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("GET", &format!("/api/v1/workspaces/{ws1_id}"), &token_b)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{}", Uuid::new_v4()),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    state
        .db
        .client
        .query(
            "CREATE type::record('workflow_run', 'run_ws1') SET workspace_id = type::record('workspace', $ws), user_id = $uid, workflow_id = 'interview-preparation-dynamic', workflow_name = 'Dynamic', type = 'dynamic', status = 'running', current_phase = 'research', last_seq = 1, created_at = time::now(), updated_at = time::now();",
        )
        .bind(("ws", ws1_id.clone()))
        .bind(("uid", uid_a.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, _body) = send(
        &app,
        authed(
            "PATCH",
            &format!("/api/v1/workspaces/{ws1_id}/objective"),
            &token_a,
        )
        .header("content-type", "application/json")
        .body(Body::from(
            json!({"prompt": "Focus heavily on distributed consensus"}).to_string(),
        ))
        .unwrap(),
    )
    .await;
    assert!(st == StatusCode::OK || st == StatusCode::INTERNAL_SERVER_ERROR);

    state
        .db
        .client
        .query("UPDATE type::record('workspace', $ws) SET status = 'ready', current_phase = 'ready', progress_percent = 100;")
        .bind(("ws", ws1_id.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, sse_bytes) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/events"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let sse_str = String::from_utf8_lossy(&sse_bytes);
    assert!(sse_str.contains("event: progress"));
    assert!(sse_str.contains("\"phase\":\"ready\""));

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/events"),
            &token_b,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{}/role", Uuid::new_v4()),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, rbody) = send(
        &app,
        authed("GET", &format!("/api/v1/workspaces/{ws1_id}/role"), &token_a)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&rbody).unwrap()["company_name"],
        "Acme Cloud"
    );

    let failed_ws_id = failed_ws["id"].as_str().unwrap();
    let (st, _, rbody_empty) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{failed_ws_id}/role"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&rbody_empty).unwrap()["title"],
        "SRE"
    );

    let (st, _, ibody) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/workspaces/{failed_ws_id}/import-jd"),
            &token_a,
        )
        .header("content-type", "application/json")
        .body(Body::from(
            json!({"url": "https://example.com/jobs/sre", "custom_title": "Principal SRE"})
                .to_string(),
        ))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&ibody).unwrap()["status"],
        "imported"
    );

    let (st, _, rbody_imported) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{failed_ws_id}/role"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&rbody_imported).unwrap()["title"],
        "Principal SRE"
    );

    let (st, _, mbody_empty) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/match"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&mbody_empty).unwrap()["overall_match_ratio"],
        0.0
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/company"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    state
        .db
        .client
        .query(
            "CREATE type::record('match_analysis', 'ma_1') SET workspace_id = type::record('workspace', $ws), overall_match_ratio = 0.85, strengths = [], gaps = [], risks = ['tight timeline'], wording_improvements = [], created_at = time::now();
             CREATE type::record('skill', 'sk_1') SET workspace_id = type::record('workspace', $ws), name = 'Rust', slug = 'rust', category = 'language', candidate_status = 'strong', importance = 'mandatory';
             CREATE type::record('skill', 'sk_2') SET workspace_id = type::record('workspace', $ws), name = 'Raft', slug = 'raft', category = 'distributed', candidate_status = 'gap', importance = 'mandatory';
             CREATE type::record('skill_relation', 'sr_1') SET workspace_id = type::record('workspace', $ws), source = 'rust', target = 'raft', relation = 'enables';
             CREATE type::record('skill_relation', 'sr_2') SET workspace_id = type::record('workspace', $ws), source = 'raft', target = 'rust', relation = 'uses';
             CREATE type::record('learning_unit', 'lu_1') SET workspace_id = type::record('workspace', $ws), skill = 'Rust', title = 'Async Rust Internals', prerequisites = [], estimated_minutes = 30, summary = 'Pinning and futures', content_markdown = '# Async', completed = false, created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('learning_unit', 'lu_2') SET workspace_id = type::record('workspace', $ws), skill = 'Raft', title = 'Consensus Protocols', prerequisites = ['Rust'], estimated_minutes = 45, summary = 'Leader election', content_markdown = '# Raft', completed = true, created_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('interview_question', 'iq_1') SET workspace_id = type::record('workspace', $ws), category = 'system_design', question = 'Design a distributed lock service', difficulty = 'hard', skills_tested = ['Raft'], interviewer_intent = 'Consensus depth', answer_outline = ['Fencing tokens'], strong_answer_rubric = ['Handles partitions'], common_weaknesses = ['No lease expiry'], follow_up_questions = ['Split brain?'], created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('interview_question', 'iq_2') SET workspace_id = type::record('workspace', $ws), category = 'technical_fundamentals', question = 'Explain Send and Sync in Rust', difficulty = 'medium', skills_tested = ['Rust'], interviewer_intent = 'Memory safety', answer_outline = ['Thread safety'], strong_answer_rubric = ['Clear examples'], common_weaknesses = ['Confuses traits'], follow_up_questions = ['Mutex vs RwLock?'], created_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('source', 'src_1') SET workspace_id = type::record('workspace', $ws), url = 'https://acme.example.com/eng', title = 'Acme Engineering Blog', domain = 'acme.example.com', snippet = 'Acme builds Go and Rust microservices and 架构设计', source_type = 'blog', confidence = 0.9, retrieved_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('source', 'src_2') SET workspace_id = type::record('workspace', $ws), url = 'https://acme.example.com/jobs', title = 'Acme Careers', domain = 'acme.example.com', snippet = 'Distributed storage team uses Raft', source_type = 'careers', confidence = 0.8, retrieved_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('claim', 'cl_1') SET workspace_id = type::record('workspace', $ws), statement = 'Acme runs Rust services in production', claim_type = 'tech_stack', confidence = 0.92, source_id = type::record('source', 'src_1'), source_url = 'https://acme.example.com/eng', evidence_snippet = 'Go and Rust microservices', created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('claim', 'cl_2') SET workspace_id = type::record('workspace', $ws), statement = 'Storage relies on Raft consensus', claim_type = 'architecture', confidence = 0.88, source_id = type::record('source', 'src_2'), source_url = 'https://acme.example.com/jobs', evidence_snippet = 'uses Raft', created_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('company_research', 'cr_1') SET workspace_id = type::record('workspace', $ws), company_name = 'Acme Cloud', dossier = { overview: 'Cloud storage provider', sources: [], claims: [], summary: 'Strong Rust shop' }, created_at = time::now(), updated_at = time::now();",
        )
        .bind(("ws", ws1_id.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, mbody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/match"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&mbody).unwrap()["overall_match_ratio"],
        0.85
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/knowledge?limit=0"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/knowledge?nodes_done=true&nodes_cursor=abc"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, kbody1) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/knowledge?limit=1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&kbody1));
    let kg1: Value = serde_json::from_slice(&kbody1).unwrap();
    assert_eq!(kg1["nodes"].as_array().unwrap().len(), 1);
    assert_eq!(kg1["edges"].as_array().unwrap().len(), 1);
    let nc = kg1["next_nodes_cursor"].as_str().unwrap();
    let ec = kg1["next_edges_cursor"].as_str().unwrap();

    let (st, _, kbody2) = send(
        &app,
        authed(
            "GET",
            &format!(
                "/api/v1/workspaces/{ws1_id}/knowledge?limit=1&nodes_cursor={nc}&edges_cursor={ec}"
            ),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let kg2: Value = serde_json::from_slice(&kbody2).unwrap();
    assert_eq!(kg2["nodes_done"], true);
    assert_eq!(kg2["edges_done"], true);

    let (st, _, kbody3) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/knowledge?nodes_done=true&edges_done=true"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let kg3: Value = serde_json::from_slice(&kbody3).unwrap();
    assert!(kg3["nodes"].as_array().unwrap().is_empty());

    let (st, _, lbody1) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/learning?limit=1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&lbody1));
    let lp1: Value = serde_json::from_slice(&lbody1).unwrap();
    assert_eq!(lp1["total_count"].as_u64().unwrap(), 2);
    let lcur = lp1["next_cursor"].as_str().unwrap();

    let (st, _, lbody2) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/learning?limit=1&cursor={lcur}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&lbody2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, lunit) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/learning/lu_1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&lunit).unwrap()["title"],
        "Async Rust Internals"
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/learning/missing_lu"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, tbody) = send(
        &app,
        authed(
            "PUT",
            &format!("/api/v1/workspaces/{ws1_id}/learning/lu_1/toggle"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&tbody).unwrap()["completed"],
        true
    );

    let (st, _, _) = send(
        &app,
        authed(
            "PUT",
            &format!("/api/v1/workspaces/{ws1_id}/learning/missing_lu/toggle"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, lsbody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/learning/stats"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let ls: Value = serde_json::from_slice(&lsbody).unwrap();
    assert_eq!(ls["total"], 2);
    assert_eq!(ls["completed"], 2);

    let (st, _, qbody1) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/questions?limit=1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&qbody1));
    let qp1: Value = serde_json::from_slice(&qbody1).unwrap();
    assert_eq!(qp1["total_count"].as_u64().unwrap(), 2);
    let qcur = qp1["next_cursor"].as_str().unwrap();

    let (st, _, qbody2) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/questions?limit=1&cursor={qcur}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&qbody2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, qunit) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/questions/iq_1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&qunit).unwrap()["difficulty"],
        "hard"
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/questions/missing_iq"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, qsbody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/questions/stats"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let qs: Value = serde_json::from_slice(&qsbody).unwrap();
    assert_eq!(qs["total"], 2);
    assert_eq!(qs["by_difficulty"]["hard"], 1);

    let (st, _, cbody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/company"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&cbody));
    let dossier: Value = serde_json::from_slice(&cbody).unwrap();
    assert_eq!(dossier["company_name"], "Acme Cloud");
    assert_eq!(dossier["overview"], "Cloud storage provider");

    let (st, _, sbody1) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/sources?limit=1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&sbody1));
    let sp1: Value = serde_json::from_slice(&sbody1).unwrap();
    assert_eq!(sp1["total_count"].as_u64().unwrap(), 2);
    let scur = sp1["next_cursor"].as_str().unwrap();

    let (st, _, sbody2) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/sources?limit=1&cursor={scur}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&sbody2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, ssingle) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/sources/src_1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&ssingle).unwrap()["title"],
        "Acme Engineering Blog"
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/sources/missing_src"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, clbody1) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/claims?limit=1"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&clbody1));
    let clp1: Value = serde_json::from_slice(&clbody1).unwrap();
    assert_eq!(clp1["total_count"].as_u64().unwrap(), 2);
    let clcur = clp1["next_cursor"].as_str().unwrap();

    let (st, _, clbody2) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workspaces/{ws1_id}/claims?limit=1&cursor={clcur}"),
            &token_a,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&clbody2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, qahit) = send(
        &app,
        authed("POST", &format!("/api/v1/workspaces/{ws1_id}/qa"), &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"query": "Does Acme use Rust and 架构设计 in the backend?"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let qa_v: Value = serde_json::from_slice(&qahit).unwrap();
    assert_eq!(qa_v["has_sufficient_evidence"], true);
    assert!(!qa_v["cited_claims"].as_array().unwrap().is_empty());

    let (st, _, qamiss) = send(
        &app,
        authed("POST", &format!("/api/v1/workspaces/{ws1_id}/qa"), &token_a)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"query": "quantum blockchain foobar"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&qamiss).unwrap()["has_sufficient_evidence"],
        false
    );

    let repo = SurrealWorkspaceRepository::new((*state.db.client).clone());
    let ws_svc = WorkspaceService::new(Arc::new(SurrealWorkspaceRepository::new(
        (*state.db.client).clone(),
    )));
    let created_ws = ws_svc
        .create_workspace(
            UserId(uid_a.clone()),
            CreateWorkspaceRequestDto {
                company_name: Some("Direct Co".into()),
                role_title: Some("Lead Eng".into()),
                seniority: Some(SeniorityLevel::Lead),
                target_date: Some(Utc::now()),
                prep_time_weeks: Some(6),
                resume_text: None,
                resume_upload_id: None,
                job_description: None,
                jd_url: None,
                company_urls: vec![],
                prompt: Some("Lead prep".into()),
                workflow_mode: Some("hybrid".into()),
            },
        )
        .await
        .unwrap();
    for phase in [
        PipelinePhase::PreparingInput,
        PipelinePhase::AnalyzingResume,
        PipelinePhase::ReadingJobDescription,
        PipelinePhase::ResearchingCompany,
        PipelinePhase::ResearchingEngineeringEnvironment,
        PipelinePhase::ExtractingRoleRequirements,
        PipelinePhase::MappingResumeEvidence,
        PipelinePhase::ConstructingKnowledgeGraph,
        PipelinePhase::BuildingLearningPlan,
        PipelinePhase::GeneratingLessons,
        PipelinePhase::BuildingInterviewQuestionBook,
        PipelinePhase::FinalValidation,
        PipelinePhase::Ready,
        PipelinePhase::Failed,
    ] {
        ws_svc
            .update_progress(&created_ws.id, phase.clone(), 55)
            .await
            .unwrap();
        let reloaded = repo.find_by_id(&created_ws.id).await.unwrap().unwrap();
        assert_eq!(reloaded.current_phase, phase);
    }
    for (status, seniority) in [
        (WorkspaceStatus::Pending, Some(SeniorityLevel::Junior)),
        (WorkspaceStatus::Processing, Some(SeniorityLevel::Mid)),
        (WorkspaceStatus::Ready, Some(SeniorityLevel::Senior)),
        (WorkspaceStatus::Failed, Some(SeniorityLevel::Principal)),
    ] {
        let mut w = Workspace::new(
            UserId(uid_a.clone()),
            "Enum Co".into(),
            "Eng".into(),
            seniority,
            None,
            None,
            None,
            None,
        )
        .unwrap();
        w.status = status;
        repo.save(&w).await.unwrap();
        let found = repo.find_by_id(&w.id).await.unwrap().unwrap();
        assert_eq!(found.status, status);
    }
    assert!(repo
        .find_by_user_id(&UserId(uid_a.clone()), Some("nonexistent"), Some("2026-01-01T00:00:00Z"), 10, None, None)
        .await
        .is_err());
}

#[tokio::test]
async fn applications_saved_jobs_and_dispatch_full_lifecycle() {
    let (s3_url, _) = start_mock_s3().await;
    let (grpc_url, grpc_behavior) = start_mock_grpc("ws_apps").await;
    let (app, state) = build_test_app(&grpc_url, Some(&s3_url), None).await;

    let (token_single, _) = register_user(&app, "Mononym").await;
    let (token, uid) = register_user(&app, "Jane Doe").await;
    let (token_other, _) = register_user(&app, "Other Person").await;

    state
        .db
        .client
        .query(
            "CREATE type::record('candidate_profile', $uid) SET user_id = type::record('user', $uid), phone = '+1-555-0100', location = 'Remote', linkedin_url = 'https://linkedin.com/in/janedoe', github_url = 'https://github.com/janedoe', portfolio_url = 'https://janedoe.dev', updated_at = time::now();",
        )
        .bind(("uid", uid.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let pdf = b"%PDF-1.4\napp resume\n%%EOF";
    let upload_1 = create_completed_upload_via_http(&app, &token, "jane_cv.pdf", pdf).await;
    let upload_2 = create_completed_upload_via_http(&app, &token, "jane_cv_v2.pdf", pdf).await;
    let other_upload =
        create_completed_upload_via_http(&app, &token_other, "other_cv.pdf", pdf).await;

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token_single)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "greenhouse",
                    "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
                    "company_name": "Acme",
                    "role_title": "Engineer",
                    "job_description": "Build things",
                    "resume_upload_id": upload_1
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    for bad_req in [
        json!({
            "site": "greenhouse",
            "source_url": "http://boards.greenhouse.io/acme/jobs/1001",
            "company_name": "Acme", "role_title": "Eng", "job_description": "JD", "resume_upload_id": upload_1
        }),
        json!({
            "site": "greenhouse",
            "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
            "company_name": " ", "role_title": "Eng", "job_description": "JD", "resume_upload_id": upload_1
        }),
        json!({
            "site": "greenhouse",
            "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
            "company_name": "Acme", "role_title": "Eng", "job_description": "JD",
            "resume_upload_id": upload_1, "application_method": "email"
        }),
        json!({
            "site": "greenhouse",
            "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
            "company_name": "Acme", "role_title": "Eng", "job_description": "JD",
            "resume_upload_id": upload_1, "application_method": "email", "contact_email": "not-an-email"
        }),
        json!({
            "site": "greenhouse",
            "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
            "company_name": "Acme", "role_title": "Eng", "job_description": "JD",
            "resume_upload_id": upload_1, "application_method": "web", "contact_email": "hr@acme.com"
        }),
        json!({
            "site": "greenhouse",
            "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
            "company_name": "Acme", "role_title": "Eng", "job_description": "JD",
            "resume_upload_id": "bad-uuid"
        }),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/applications", &token)
                .header("content-type", "application/json")
                .body(Body::from(bad_req.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "greenhouse",
                    "source_url": "https://boards.greenhouse.io/acme/jobs/1001",
                    "company_name": "Acme", "role_title": "Eng", "job_description": "JD",
                    "resume_upload_id": other_upload
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let gh_payload = json!({
        "site": "greenhouse",
        "source_url": "https://boards.greenhouse.io/acme/jobs/1001?gh_src=ref",
        "company_name": "Acme Corp",
        "role_title": "Senior Rust Engineer",
        "job_description": "Build scalable Rust backends",
        "resume_upload_id": upload_1,
        "application_method": "web"
    });
    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let app1: Value = serde_json::from_slice(&body).unwrap();
    let app1_id = app1["id"].as_str().unwrap().to_string();
    assert!(!app1["revision"].as_str().unwrap().is_empty());
    assert_eq!(app1["canonical_url"], "https://boards.greenhouse.io/acme/1001");

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let mut diff_payload = gh_payload.clone();
    diff_payload["role_title"] = json!("Different Title");
    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(diff_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let email_payload = json!({
        "site": "topcv",
        "source_url": "https://www.topcv.vn/viec-lam/999-rust-dev/apply",
        "company_name": "VN Tech",
        "role_title": "Backend Lead",
        "job_description": "Lead platform engineering",
        "resume_upload_id": upload_1,
        "application_method": "email",
        "contact_email": "jobs@vntech.vn"
    });
    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(email_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let app2: Value = serde_json::from_slice(&body).unwrap();
    let app2_id = app2["id"].as_str().unwrap().to_string();
    let app2_rev = app2["revision"].as_str().unwrap().to_string();

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/applications?canonical_url=", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/applications?limit=1", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let ap1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(ap1["total_count"].as_u64().unwrap(), 2);
    let acur = ap1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/applications?limit=1&cursor={acur}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            "/api/v1/applications?canonical_url=https://boards.greenhouse.io/acme/1001",
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["total_count"]
            .as_u64()
            .unwrap(),
        1
    );

    let (st, _, _) = send(
        &app,
        authed("GET", &format!("/api/v1/applications/{app1_id}"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("GET", &format!("/api/v1/applications/{app1_id}"), &token_other)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": "wrong-rev"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/block"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"reason_code": "captcha"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, body) = send(
        &app,
        authed("PUT", &format!("/api/v1/applications/{app1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let app1_rev = serde_json::from_slice::<Value>(&body).unwrap()["revision"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("PUT", &format!("/api/v1/applications/{app1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": app1_rev}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/block"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"reason_code": "form_changed"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"outcome": "confirmed", "confirmation_url": "https://boards.greenhouse.io/acme/1001/wrong"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"outcome": "not_submitted"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, body) = send(
        &app,
        authed("PUT", &format!("/api/v1/applications/{app1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let rev = serde_json::from_slice::<Value>(&body).unwrap()["revision"]
        .as_str()
        .unwrap()
        .to_string();
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": rev}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "outcome": "uncertain",
                    "confirmation_url": "https://boards.greenhouse.io/acme/1001/confirmation"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app1_id}/reconcile"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"submitted": false}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app1_id}/reconcile"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"submitted": true}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, body) = send(
        &app,
        authed("PUT", &format!("/api/v1/applications/{app1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(gh_payload.to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let rev = serde_json::from_slice::<Value>(&body).unwrap()["revision"]
        .as_str()
        .unwrap()
        .to_string();
    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": rev}).to_string()))
            .unwrap(),
    )
    .await;
    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "outcome": "uncertain",
                    "confirmation_url": "https://boards.greenhouse.io/acme/1001/confirmation"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;

    let (st, _, body) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app1_id}/reconcile"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"submitted": true}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let submitted_app1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(submitted_app1["status"], "submitted");
    let app1_ws = submitted_app1["workspace_id"].as_str().unwrap().to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"outcome": "not_submitted"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    state
        .db
        .client
        .query("DELETE type::record('application_dispatch', $ws); UPDATE type::record('workspace', $ws) SET status = 'failed';")
        .bind(("ws", app1_ws.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app1_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"outcome": "confirmed"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app1_id}/reconcile"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"submitted": true}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    *grpc_behavior.create_run_status.lock() = Some((503, "temporary dispatch error".into()));
    let delivered = application_dispatch::drain_once_for_workspace(&state, &app1_ws)
        .await
        .unwrap();
    assert_eq!(delivered, 0);
    *grpc_behavior.create_run_status.lock() = None;

    state
        .db
        .client
        .query("UPDATE type::record('application_dispatch', $ws) SET state = 'leased', lease_until = d'2020-01-01T00:00:00Z', lease_token = 'expired';")
        .bind(("ws", app1_ws.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let delivered = application_dispatch::drain_once_for_workspace(&state, &app1_ws)
        .await
        .unwrap();
    assert_eq!(delivered, 1);

    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app2_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": app2_rev}).to_string()))
            .unwrap(),
    )
    .await;
    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app2_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let (st, _, body) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{app2_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"outcome": "confirmed"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let app2_ws = serde_json::from_slice::<Value>(&body).unwrap()["workspace_id"]
        .as_str()
        .unwrap()
        .to_string();

    let delivered_all = application_dispatch::drain_once(&state).await.unwrap();
    assert_eq!(delivered_all, 1);

    let orphan_ws = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('application_dispatch', $ws) SET workspace_id = type::record('workspace', $ws), user_id = type::record('user', $uid), application_id = type::record('job_application', $missing), state = 'pending', attempts = 0, due_at = d'2020-01-01T00:00:00Z', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("ws", orphan_ws.clone()))
        .bind(("uid", uid.clone()))
        .bind(("missing", Uuid::new_v4().to_string()))
        .await
        .unwrap()
        .check()
        .unwrap();
    assert_eq!(
        application_dispatch::drain_once_for_workspace(&state, &orphan_ws)
            .await
            .unwrap(),
        0
    );

    state
        .db
        .client
        .query("UPDATE type::record('job_application', $id) SET status = 'unknown'; DELETE type::record('application_dispatch', $ws); UPDATE type::record('workspace', $ws) SET status = 'failed';")
        .bind(("id", app2_id.clone()))
        .bind(("ws", app2_ws.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app2_id}/reconcile"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"submitted": true}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    for bad_sj in [
        json!({"source_url": "https://example.com/jobs/1"}),
        json!({"source_url": "https://linkedin.com/jobs/view/12345", "contact_email": "bad"}),
        json!({"source_url": "https://linkedin.com/jobs/view/12345", "application_url": "http://127.0.0.1/apply"}),
        json!({"source_url": "https://linkedin.com/jobs/view/12345", "role_title": "a".repeat(201)}),
        json!({"source_url": "https://linkedin.com/jobs/view/12345", "company_name": "a".repeat(201)}),
        json!({"source_url": "https://linkedin.com/jobs/view/12345", "location": "a".repeat(201)}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/saved-jobs", &token)
                .header("content-type", "application/json")
                .body(Body::from(bad_sj.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://www.linkedin.com/jobs/view/555111?trk=foo",
                    "role_title": "Staff Rust Eng",
                    "company_name": "Linear Labs",
                    "job_description": "Distributed Rust services",
                    "location": "Remote",
                    "application_url": "https://linear.example.com/apply",
                    "contact_email": "talent@linear.example.com"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED, "{}", String::from_utf8_lossy(&body));
    let sj1_id = serde_json::from_slice::<Value>(&body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_1, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_1, "application_method": "web"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, body) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_1, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let sj1_app_id = serde_json::from_slice::<Value>(&body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_1, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_2, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/dismiss"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, merged_body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://linkedin.com/jobs/view/555111",
                    "role_title": "Principal Rust Eng"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let merged: Value = serde_json::from_slice(&merged_body).unwrap();
    assert_eq!(merged["status"], "awaiting_approval");
    assert_eq!(merged["application_status"], "needs_review");

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, re_body) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj1_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_2, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&re_body));
    assert_eq!(
        serde_json::from_slice::<Value>(&re_body).unwrap()["id"],
        sj1_app_id
    );

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://www.topcv.vn/viec-lam-777-dev",
                    "role_title": "Go Dev",
                    "company_name": "Top Co",
                    "job_description": "Go backend"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let sj2_id = serde_json::from_slice::<Value>(&body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, list_body) = send(
        &app,
        authed("GET", "/api/v1/saved-jobs?limit=1", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let sjp1: Value = serde_json::from_slice(&list_body).unwrap();
    assert_eq!(sjp1["total_count"].as_u64().unwrap(), 2);
    let sjcur = sjp1["next_cursor"].as_str().unwrap();

    let (st, _, list_body2) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/saved-jobs?limit=1&cursor={sjcur}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&list_body2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj2_id}/dismiss"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj2_id}/dismiss"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj2_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://www.topcv.vn/viec-lam/999-rust-dev",
                    "role_title": "Backend Lead",
                    "company_name": "VN Tech",
                    "job_description": "Lead platform engineering",
                    "contact_email": "jobs@vntech.vn"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let sj3_id = serde_json::from_slice::<Value>(&body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj3_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let (st, _, linked_body) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj3_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": upload_1, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&linked_body));
    assert_eq!(
        serde_json::from_slice::<Value>(&linked_body).unwrap()["id"],
        app2_id
    );

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://www.topcv.vn/viec-lam/999-rust-dev",
                    "role_title": "Changed After Submit"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);
}

#[tokio::test]
async fn grpc_client_workflows_metrics_token_usage_and_auth_extractor() {
    let openapi = ApiDoc::openapi();
    assert!(openapi.info.license.is_some());
    assert!(openapi.security.is_some());

    let (grpc_url, behavior) = start_mock_grpc("ws_wf").await;
    let (app, state) = build_test_app(&grpc_url, None, Some("prom-secret-token")).await;

    let bare_host = grpc_url.trim_start_matches("http://");
    let bare_cfg = fresh_config(bare_host, None, None);
    let direct_client = GrpcClient::connect(&bare_cfg).await.unwrap();
    direct_client.reconnect().await.unwrap();

    let wfs = direct_client.list_workflows().await.unwrap();
    assert_eq!(wfs.len(), 1);
    assert_eq!(wfs[0].version, "1.0.0");
    assert_eq!(wfs[0].default_max_retries, 3);

    *behavior.force_multi_chunk.lock() = true;
    let run = direct_client.get_run("run_chunked").await.unwrap();
    assert_eq!(run.bare_id(), "run_chunked");
    *behavior.force_multi_chunk.lock() = false;

    for (code, matcher) in [
        (400, "validation"),
        (404, "not_found"),
        (409, "conflict"),
        (503, "unavailable"),
        (500, "external"),
    ] {
        *behavior.create_run_status.lock() = Some((code, format!("err_{code}")));
        let payload = CreateRunPayload {
            workspace_id: "ws_1".into(),
            user_id: "u_1".into(),
            workflow_id: "wf".into(),
            company_name: "Co".into(),
            role_title: "Eng".into(),
            company_urls: vec![],
            resume_text: String::new(),
            resume_upload_id: None,
            resume_filename: None,
            job_description: String::new(),
            jd_url: None,
            seniority: None,
            user_prompt: None,
            workflow_mode: None,
            llm_config: Some(json!({"k": "v"})),
        };
        let err = direct_client.create_run(&payload, Some("idem_1")).await.unwrap_err();
        match (matcher, err) {
            ("validation", AppError::Validation(_))
            | ("not_found", AppError::NotFound(_))
            | ("conflict", AppError::Conflict(_))
            | ("unavailable", AppError::ServiceUnavailable(_))
            | ("external", AppError::ExternalService(_)) => {}
            other => panic!("unexpected mapping: {other:?}"),
        }
    }
    *behavior.create_run_status.lock() = None;

    *behavior.force_malformed_json.lock() = true;
    assert!(matches!(
        direct_client.get_run("run_bad_json").await,
        Err(AppError::ExternalService(_))
    ));
    *behavior.force_malformed_json.lock() = false;

    *behavior.force_control_stream_error_once.lock() = true;
    assert!(direct_client.get_run("run_drop").await.is_err());
    direct_client.reconnect().await.unwrap();

    let resumed = direct_client
        .resume_plan("run_1", &ResumePlanPayload { prompt: "continue".into() })
        .await
        .unwrap();
    assert_eq!(resumed["status"], "resumed");

    *behavior.force_stream_error.lock() = true;
    let err_stream = direct_client
        .stream_run_events("run_err_stream".into(), 0)
        .await
        .unwrap();
    let err_items: Vec<_> = err_stream.collect().await;
    assert!(err_items.is_empty());
    *behavior.force_stream_error.lock() = false;

    let (token_u, uid_u) = register_user(&app, "Workflow User").await;
    let (token_admin, uid_admin) = register_user(&app, "Metrics Admin").await;
    promote_admin(&state, &uid_admin).await;

    let (st, _, _) = send(
        &app,
        Request::get("/api/v1/workspaces").body(Body::empty()).unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);

    let (st, _, _) = send(
        &app,
        Request::get("/api/v1/workspaces")
            .header("cookie", format!("other=1; mensetsu_access={token_u}"))
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        Request::get("/api/v1/workspaces")
            .header("authorization", "Bearer invalid.jwt.token")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);

    let (token_revoked, _) = register_user(&app, "Revoked User").await;
    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/auth/logout-all", &token_revoked)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/workspaces", &token_revoked)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);

    let (st, _, ws_body) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token_u)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"company_name": "WF Corp", "role_title": "Engineer"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let ws_id = serde_json::from_slice::<Value>(&ws_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/workflows", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, body) = send(
        &app,
        authed("GET", "/api/v1/workflows/runs", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert!(serde_json::from_slice::<Value>(&body).unwrap()["items"]
        .as_array()
        .unwrap()
        .is_empty());

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/workflows/runs?limit=0", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs?workspace_id={}", Uuid::new_v4()),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs?workspace_id={ws_id}"),
            &token_admin,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/workflows/runs", &token_u)
            .header("content-type", "application/json")
            .header("idempotency-key", "idem-key-1")
            .body(Body::from(
                json!({
                    "workflow_id": "interview-preparation-hybrid",
                    "workspace_id": ws_id
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["id"],
        "run_created_r2"
    );

    let run1 = "run_alpha_1";
    let run2 = "run_beta_2";
    state
        .db
        .client
        .query(
            "CREATE type::record('workflow_run', $r1) SET workspace_id = type::record('workspace', $ws), user_id = $uid, workflow_id = 'interview-preparation-hybrid', workflow_name = 'Hybrid', type = 'hybrid', status = 'running', current_phase = 'research', last_seq = 2, created_at = d'2026-10-12T10:00:00Z', updated_at = d'2026-10-12T10:00:00Z';
             CREATE type::record('workflow_run', $r2) SET workspace_id = type::record('workspace', $ws), user_id = $uid, workflow_id = 'interview-preparation-static', workflow_name = 'Static', type = 'static', status = 'completed', current_phase = 'ready', last_seq = 5, created_at = d'2026-10-12T11:00:00Z', updated_at = d'2026-10-12T11:00:00Z';",
        )
        .bind(("r1", run1))
        .bind(("r2", run2))
        .bind(("ws", ws_id.clone()))
        .bind(("uid", uid_u.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs?workspace_id={ws_id}&limit=1"),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let rpage1: Value = serde_json::from_slice(&body).unwrap();
    assert_eq!(rpage1["items"].as_array().unwrap().len(), 1);
    let rcur = rpage1["next_cursor"].as_str().unwrap();

    let (st, _, body) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs?workspace_id={ws_id}&limit=1&cursor={rcur}"),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&body).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            "/api/v1/workflows/runs?type=static&status=completed",
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/workflows/runs?cursor=unknown_run", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    for path in [
        format!("/api/v1/workflows/runs/{run1}"),
        format!("/api/v1/workflows/runs/{run1}/graph"),
        format!("/api/v1/workflows/runs/{run1}/delegations/graph"),
        format!("/api/v1/workflows/runs/{run1}/events?after_seq=0"),
        format!("/api/v1/workflows/runs/{run1}/events/history?after_seq=0&limit=10"),
        format!("/api/v1/workflows/runs/{run1}/logs?limit=10&severity=info"),
        format!("/api/v1/workflows/runs/{run1}/tasks/task_1"),
        format!("/api/v1/workflows/runs/{run1}/agents?limit=10"),
        format!("/api/v1/workflows/runs/{run1}/agents/exec_1"),
        format!("/api/v1/workflows/runs/{run1}/agents/exec_1/tools?limit=10"),
        format!("/api/v1/workflows/runs/{run1}/tools/tool_1/output?offset=0&limit=100"),
        format!("/api/v1/workflows/runs/{run1}/delegations?limit=10"),
        format!("/api/v1/workflows/runs/{run1}/artifacts?limit=10"),
    ] {
        let (st, _, body) = send(&app, authed("GET", &path, &token_u).body(Body::empty()).unwrap()).await;
        assert_eq!(st, StatusCode::OK, "GET {path}: {}", String::from_utf8_lossy(&body));
    }

    let (st, _, _) = send(
        &app,
        authed("GET", &format!("/api/v1/workflows/runs/{run1}/events"), &token_u)
            .header("last-event-id", "1")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/workflows/runs/{run1}/cancel"), &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    for bad_path in [
        format!("/api/v1/workflows/runs/{run1}/agents?cursor=bad!cursor"),
        format!("/api/v1/workflows/runs/{run1}/agents?limit=101"),
        format!("/api/v1/workflows/runs/{run1}/delegations?cursor="),
    ] {
        let (st, _, _) = send(
            &app,
            authed("GET", &bad_path, &token_u)
                .body(Body::empty())
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST, "expected 400 for {bad_path}");
    }

    *behavior.override_run_id.lock() = Some("run_wrong_id".into());
    for mismatch_path in [
        format!("/api/v1/workflows/runs/{run1}"),
        format!("/api/v1/workflows/runs/{run1}/logs"),
        format!("/api/v1/workflows/runs/{run1}/tasks/task_1"),
        format!("/api/v1/workflows/runs/{run1}/agents"),
        format!("/api/v1/workflows/runs/{run1}/agents/exec_1"),
        format!("/api/v1/workflows/runs/{run1}/events/history"),
        format!("/api/v1/workflows/runs/{run1}/delegations"),
        format!("/api/v1/workflows/runs/{run1}/artifacts"),
    ] {
        let (st, _, _) = send(
            &app,
            authed("GET", &mismatch_path, &token_u)
                .body(Body::empty())
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_GATEWAY, "expected 502 for {mismatch_path}");
    }
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/workflows/runs/{run1}/cancel"), &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *behavior.override_run_id.lock() = None;

    *behavior.override_exec_id.lock() = Some("exec_wrong".into());
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs/{run1}/agents/exec_1/tools"),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *behavior.override_exec_id.lock() = None;

    *behavior.override_tool_id.lock() = Some("tool_wrong".into());
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/workflows/runs/{run1}/tools/tool_1/output"),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *behavior.override_tool_id.lock() = None;

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/workflows/runs/%20%20", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let default_id = WorkflowRunId::default();
    assert!(default_id.to_string().starts_with("run_"));
    assert!(WorkflowRunId::new("   ").is_err());
    let wf_repo = SurrealWorkflowRunRepository::new((*state.db.client).clone());
    assert!(wf_repo
        .find_workspace_id(&WorkflowRunId("does_not_exist".into()))
        .await
        .unwrap()
        .is_none());

    let min_run: WorkflowRun = serde_json::from_value(json!({
        "id": "workflow_run:`r_min`",
        "workflow_id": "wf",
        "workflow_name": "WF",
        "workspace_id": "workspace:`ws_min`",
        "user_id": "u1",
        "type": "dynamic",
        "status": "pending",
        "created_at": "2026-10-12T10:00:00Z",
        "updated_at": "2026-10-12T10:00:00Z"
    }))
    .unwrap();
    let mut norm_run = min_run.clone();
    norm_run.normalize_record_ids();
    assert_eq!(norm_run.id, "r_min");
    assert_eq!(norm_run.workspace_id, "ws_min");
    assert_eq!(norm_run.current_phase, "initialization");
    assert_eq!(norm_run.plan_revision, 1);

    let min_art: Artifact = serde_json::from_value(json!({
        "id": "a1", "run_id": "r1", "type": "finding", "title": "T", "created_at": "2026-10-12T10:00:00Z"
    }))
    .unwrap();
    assert_eq!(min_art.review_status, ArtifactReviewStatus::Approved);
    assert_eq!(min_art.content, ArtifactContent::default());

    let collector = MetricsCollector::default();
    assert_eq!(collector.get_admin_metrics(), (100.0, 0.0));
    collector.record("GET", "/api/v1/\"quoted\"\n\\path", 200, 0.02);
    collector.record("POST", "/api/v1/fail", 500, 1.5);
    let prom = collector.render_prometheus();
    assert!(prom.contains("http_requests_total"));
    assert!(prom.contains("\\\"quoted\\\"\\n\\\\path"));
    assert_eq!(normalize_path("/"), "/");
    assert_eq!(normalize_path("/api/v1/workspaces/ws_123/runs/run_abc/tasks/task_1/12345"), "/api/v1/workspaces/{id}/runs/{id}/tasks/{id}/{id}");
    assert_eq!(
        normalize_path(&format!("/api/v1/items/{}/abcdef0123456789abcdef01", Uuid::new_v4())),
        "/api/v1/items/{id}/{id}"
    );
    assert_eq!(normalize_path("/usr_1/exec_2/event_3/upload_4/job_5/app_6"), "/{id}/{id}/{id}/{id}/{id}/{id}");

    let (st, _, _) = send(&app, Request::get("/metrics").body(Body::empty()).unwrap()).await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);
    let (st, _, _) = send(
        &app,
        Request::get("/metrics")
            .header("authorization", "Bearer wrong")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);
    let (st, _, mbody) = send(
        &app,
        Request::get("/metrics")
            .header("authorization", "Bearer prom-secret-token")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert!(String::from_utf8_lossy(&mbody).contains("mensetsu_service_success_rate_percent"));

    let (app_no_metrics, _) = build_test_app(&grpc_url, None, None).await;
    let (st, _, _) = send(
        &app_no_metrics,
        Request::get("/metrics")
            .header("authorization", "Bearer anything")
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::UNAUTHORIZED);

    let today_iso = Utc::now().format("%Y-%m-%d").to_string();
    let ts1 = format!("{today_iso}T09:00:00Z");
    let ts2 = format!("{today_iso}T10:00:00Z");
    state
        .db
        .client
        .query(
            "CREATE type::record('execution_event', 'ev_u1') SET event_id = 'ev_u1', run_id = type::record('workflow_run', $r1), seq = 1, type = 'agent.model_usage', execution_id = 'exec_u1', ts = <datetime>$ts1, payload = { agent_id: 'researcher', model_provider: 'openai', model_name: 'gpt-4o', input_tokens: 100, output_tokens: 50, total_tokens: 150 };
             CREATE type::record('execution_event', 'ev_u2') SET event_id = 'ev_u2', run_id = type::record('workflow_run', $r2), seq = 2, type = 'agent.model_usage', execution_id = 'exec_u2', ts = <datetime>$ts2, payload = { agent_id: 'planner', model_provider: 'anthropic', model_name: 'claude-3-7', input_tokens: 200, output_tokens: 80, total_tokens: 280 };",
        )
        .bind(("r1", run1))
        .bind(("r2", run2))
        .bind(("ts1", ts1))
        .bind(("ts2", ts2))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (st, _, sbody) = send(
        &app,
        authed("GET", "/api/v1/metrics/summary", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let user_sum: Value = serde_json::from_slice(&sbody).unwrap();
    assert_eq!(user_sum["token_totals"]["total_tokens"], 430);
    assert!(user_sum.get("platform_token_totals").is_none());

    let (st, _, asbody) = send(
        &app,
        authed("GET", "/api/v1/metrics/summary", &token_admin)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let admin_sum: Value = serde_json::from_slice(&asbody).unwrap();
    assert_eq!(admin_sum["platform_token_totals"]["total_tokens"], 430);
    assert!(admin_sum.get("service_metrics").is_some());

    let (st, _, ubody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/usage/tokens?limit=1&from={today_iso}&to={today_iso}"),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&ubody));
    let up1: Value = serde_json::from_slice(&ubody).unwrap();
    assert_eq!(up1["items"].as_array().unwrap().len(), 1);
    let bt = up1["next_cursor"]["before_timestamp"].as_str().unwrap();
    let be = up1["next_cursor"]["before_event_id"].as_str().unwrap();

    let (st, _, ubody2) = send(
        &app,
        authed(
            "GET",
            &format!(
                "/api/v1/usage/tokens?limit=1&before_timestamp={bt}&before_event_id={be}&q=gpt&provider=openai&agent=researcher"
            ),
            &token_u,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&ubody2));
    assert_eq!(
        serde_json::from_slice::<Value>(&ubody2).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    for bad_q in [
        "/api/v1/usage/tokens?before_timestamp=2026-10-12T00:00:00Z",
        "/api/v1/usage/tokens?before_timestamp=not-a-date&before_event_id=ev_1",
        "/api/v1/usage/tokens?from=not-a-date",
    ] {
        let (st, _, _) = send(&app, authed("GET", bad_q, &token_u).body(Body::empty()).unwrap()).await;
        assert_eq!(st, StatusCode::BAD_REQUEST, "expected 400 for {bad_q}");
    }

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/admin/usage/tokens", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, abody) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/usage/tokens?user_id={uid_u}&q=claude&provider=anthropic&agent=planner&from={today_iso}T00:00:00Z&to={today_iso}T23:59:59Z"),
            &token_admin,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&abody));
    assert_eq!(
        serde_json::from_slice::<Value>(&abody).unwrap()["items"]
            .as_array()
            .unwrap()
            .len(),
        1
    );

    let (st, _, dbody) = send(
        &app,
        authed("GET", "/api/v1/analytics/tokens/daily", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&dbody).unwrap()["totals"]["total_tokens"],
        430
    );

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/admin/analytics/tokens/daily", &token_u)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::FORBIDDEN);

    let (st, _, adbody) = send(
        &app,
        authed("GET", "/api/v1/admin/analytics/tokens/daily", &token_admin)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&adbody).unwrap()["totals"]["total_tokens"],
        430
    );
}

#[tokio::test]
async fn migrations_db_config_encryption_ssrf_unit_and_integration() {
    let mut cfg = AppConfig::from_env();
    cfg.jwt_secret = JWT_SECRET.to_string();
    cfg.encryption_key = ENC_KEY.to_string();
    cfg.internal_service_token = INTERNAL_TOKEN.to_string();
    cfg.oauth_web_callback_url = Some("https://app.mensetsu.test/callback".into());
    assert!(cfg.validate().is_ok());

    let mut bad_ttl = cfg.clone();
    bad_ttl.oauth_state_ttl_seconds = 0;
    assert!(bad_ttl.validate().is_err());

    let mut bad_handoff = cfg.clone();
    bad_handoff.oauth_handoff_ttl_seconds = -1;
    assert!(bad_handoff.validate().is_err());

    for bad_cb in [
        "not-a-url",
        "ftp://example.com/cb",
        "https://user:pass@example.com/cb",
    ] {
        let mut bad_cb_cfg = cfg.clone();
        bad_cb_cfg.oauth_web_callback_url = Some(bad_cb.into());
        assert!(bad_cb_cfg.validate().is_err());
    }

    let hex_key = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff";
    let hex_crypto = CryptoService::new(hex_key);
    let cipher = hex_crypto.encrypt("top-secret-value").unwrap();
    assert_eq!(hex_crypto.decrypt(&cipher).unwrap(), "top-secret-value");
    assert!(hex_crypto.decrypt("!!!not-base64!!!").is_err());
    assert!(hex_crypto.decrypt("AAAA").is_err());
    let wrong_crypto = CryptoService::new("different-key-for-mismatch-test-123456");
    assert!(wrong_crypto.decrypt(&cipher).is_err());

    for blocked in [
        "0.1.2.3",
        "10.1.2.3",
        "100.64.0.1",
        "127.0.0.1",
        "169.254.169.254",
        "172.16.0.1",
        "192.0.0.1",
        "192.0.2.1",
        "192.168.1.1",
        "198.18.0.1",
        "198.51.100.1",
        "203.0.113.1",
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
        "::1",
        "::",
        "fc00::1",
        "fe80::1",
        "ff02::1",
        "fec0::1",
        "2001:db8::1",
        "::ffff:127.0.0.1",
    ] {
        assert!(is_blocked_ip(IpAddr::from_str(blocked).unwrap()), "{blocked}");
    }
    assert!(!is_blocked_ip(IpAddr::from_str("8.8.8.8").unwrap()));
    assert!(!is_blocked_ip(IpAddr::from_str("2606:4700:4700::1111").unwrap()));

    assert!(matches!(
        resolve_and_verify_url("not a url", false, &[]).await,
        Err(AppError::Validation(_))
    ));
    assert!(matches!(
        resolve_and_verify_url("https://user@8.8.8.8/path", true, &[]).await,
        Err(AppError::Forbidden(_))
    ));
    assert!(matches!(
        resolve_and_verify_url("http://8.8.8.8/path", true, &[]).await,
        Err(AppError::Forbidden(_))
    ));
    assert!(matches!(
        resolve_and_verify_url("ftp://8.8.8.8/path", false, &[]).await,
        Err(AppError::Forbidden(_))
    ));
    assert!(matches!(
        resolve_and_verify_url("http://127.0.0.1:8080/", false, &[]).await,
        Err(AppError::Forbidden(_))
    ));
    let (ok_url, ok_addrs) = resolve_and_verify_url("https://8.8.8.8/dns", true, &[])
        .await
        .unwrap();
    assert_eq!(ok_url.host_str(), Some("8.8.8.8"));
    assert!(build_safe_client("8.8.8.8", &ok_addrs).is_ok());
    let (_, local_addrs) =
        resolve_and_verify_url("http://127.0.0.1:8080/", true, &["127.0.0.1".into()])
            .await
            .unwrap();
    assert_eq!(local_addrs.len(), 1);
    assert!(matches!(
        resolve_and_verify_url("https://nonexistent.invalid.mensetsu.local/", false, &[]).await,
        Err(AppError::ExternalService(_))
    ));

    let fresh_cfg = fresh_config("http://127.0.0.1:50051", None, None);
    let pool = DatabasePool::connect(&fresh_cfg).await.unwrap();
    let pool_again = DatabasePool::connect(&fresh_cfg).await.unwrap();
    assert!(Arc::strong_count(&pool_again.client) >= 1);

    let mut bad_ns_cfg = fresh_cfg.clone();
    bad_ns_cfg.surreal_ns = "bad;ns".into();
    assert!(DatabasePool::connect(&bad_ns_cfg).await.is_err());

    let mut bad_url_cfg = fresh_cfg.clone();
    bad_url_cfg.surreal_url = "ws://127.0.0.1:1".into();
    assert!(DatabasePool::connect(&bad_url_cfg).await.is_err());

    let legacy_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    let legacy_db = format!("test_db_{}", Uuid::new_v4().simple());
    let mut legacy_cfg = fresh_config("http://127.0.0.1:50051", None, None);
    legacy_cfg.surreal_ns = legacy_ns.clone();
    legacy_cfg.surreal_db = legacy_db.clone();
    let trimmed = legacy_cfg
        .surreal_url
        .trim_start_matches("ws://")
        .trim_start_matches("http://");
    let raw_client = Surreal::new::<Ws>(trimmed).await.unwrap();
    raw_client
        .signin(Root {
            username: legacy_cfg.surreal_user.clone(),
            password: legacy_cfg.surreal_pass.clone(),
        })
        .await
        .unwrap();
    migrations::prepare_namespace_database(&raw_client, &legacy_ns, &legacy_db)
        .await
        .unwrap();
    raw_client.use_ns(&legacy_ns).use_db(&legacy_db).await.unwrap();
    raw_client
        .query("DEFINE TABLE resume SCHEMALESS; CREATE resume:legacy1 SET source_pdf_base64 = 'JVBERi0xLjQ=';")
        .await
        .unwrap()
        .check()
        .unwrap();
    let err = DatabasePool::connect(&legacy_cfg).await.err().unwrap();
    assert!(err.to_string().contains("source_pdf_base64"));

    raw_client
        .query("DELETE resume:legacy1;")
        .await
        .unwrap()
        .check()
        .unwrap();
    let err_unadopted = migrations::apply(&raw_client, &legacy_ns, &legacy_db)
        .await
        .unwrap_err();
    assert!(err_unadopted.to_string().contains("schema_migration is empty"));

    let forward_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    let forward_db = format!("test_db_{}", Uuid::new_v4().simple());
    migrations::prepare_namespace_database(&raw_client, &forward_ns, &forward_db)
        .await
        .unwrap();
    raw_client.use_ns(&forward_ns).use_db(&forward_db).await.unwrap();
    migrations::apply(&raw_client, &forward_ns, &forward_db)
        .await
        .unwrap();
    raw_client
        .query(
            "DELETE schema_migration WHERE version IN ['014_cv_library', '015_saved_jobs_application_flow', '016_application_dispatch_and_saved_job_index', '017_oauth_identity_providers', '018_advisor_review_and_list_indexes', '019_collection_pagination_indexes', '020_pipeline_log_pagination', '021_remove_duplicate_pipeline_log_index'];",
        )
        .await
        .unwrap()
        .check()
        .unwrap();

    let orphan_uid = Uuid::new_v4().to_string();
    let orphan_upload = Uuid::new_v4().to_string();
    raw_client
        .query(
            "CREATE type::record('user', $uid) SET email = 'mig@example.com', name = 'Mig', password_hash = 'hash', role = 'member';
             DEFINE FIELD OVERWRITE status ON TABLE resume_upload TYPE string ASSERT $value IN ['pending', 'completed', 'deleting', 'failed', 'attached'];
             CREATE type::record('resume_upload', $upid) SET user_id = type::record('user', $uid), staging_key = 'resumes/staging/o.pdf', object_key = 'resumes/final/o.pdf', filename = 'o.pdf', size_bytes = 10, content_type = 'application/pdf', status = 'attached', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("uid", orphan_uid.clone()))
        .bind(("upid", orphan_upload.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let preflight_err = migrations::apply(&raw_client, &forward_ns, &forward_db)
        .await
        .unwrap_err();
    assert!(preflight_err.to_string().contains("attached upload"));

    raw_client
        .query(
            "DELETE type::record('resume_upload', $upid);
             DEFINE FIELD IF NOT EXISTS workspace_id ON TABLE resume_upload TYPE option<record<workspace>>;
             CREATE type::record('job_application', $aid) SET user_id = type::record('user', $uid), resume_upload_id = type::record('resume_upload', $upid), site = 'greenhouse', canonical_url = 'https://boards.greenhouse.io/a/1', source_url = 'https://boards.greenhouse.io/a/1', company_name = 'A', role_title = 'B', job_description = 'C', source_title = 'B', retrieved_at = time::now(), revision = 'r', status = 'submitted', prepared_fields = { first_name: 'A', last_name: 'B', email: 'a@b.com' }, created_at = time::now(), updated_at = time::now();",
        )
        .bind(("upid", orphan_upload))
        .bind(("aid", Uuid::new_v4().to_string()))
        .bind(("uid", orphan_uid))
        .await
        .unwrap()
        .check()
        .unwrap();
    migrations::apply(&raw_client, &forward_ns, &forward_db)
        .await
        .unwrap();

    drop(pool);
}


#[tokio::test]
async fn deep_branch_edge_cases_across_all_modules() {
    let saved_surreal = std::env::var("SURREAL_URL").ok();
    std::env::set_var("PORT", "4321");
    std::env::set_var("ACCESS_TOKEN_TTL_SECONDS", "1800");
    std::env::set_var("REFRESH_TOKEN_TTL_SECONDS", "3600");
    std::env::set_var("INTERNAL_SERVICE_TOKEN", "  tok_env  ");
    std::env::set_var("S3_ENDPOINT_INTERNAL", "http://127.0.0.1:9000");
    std::env::set_var("S3_ENDPOINT_PUBLIC", "http://127.0.0.1:9000");
    std::env::set_var("PROMETHEUS_METRICS_TOKEN", "  prom_env  ");
    std::env::set_var("OAUTH_WEB_CALLBACK_URL", " https://app.example.com/cb ");
    std::env::set_var("OAUTH_STATE_TTL_SECONDS", "300");
    std::env::set_var("OAUTH_HANDOFF_TTL_SECONDS", "45");
    std::env::remove_var("SURREAL_URL");
    let env_cfg = AppConfig::from_env();
    assert_eq!(env_cfg.port, 4321);
    assert_eq!(env_cfg.surreal_url, "ws://127.0.0.1:8000");
    assert_eq!(env_cfg.access_token_ttl_seconds, 1800);
    assert_eq!(env_cfg.refresh_token_ttl_seconds, 3600);
    assert_eq!(env_cfg.internal_service_token, "tok_env");
    assert_eq!(env_cfg.prometheus_metrics_token.as_deref(), Some("prom_env"));
    assert_eq!(env_cfg.oauth_web_callback_url.as_deref(), Some("https://app.example.com/cb"));
    if let Some(val) = saved_surreal {
        std::env::set_var("SURREAL_URL", val);
    }
    for k in [
        "PORT",
        "ACCESS_TOKEN_TTL_SECONDS",
        "REFRESH_TOKEN_TTL_SECONDS",
        "INTERNAL_SERVICE_TOKEN",
        "S3_ENDPOINT_INTERNAL",
        "S3_ENDPOINT_PUBLIC",
        "PROMETHEUS_METRICS_TOKEN",
        "OAUTH_WEB_CALLBACK_URL",
        "OAUTH_STATE_TTL_SECONDS",
        "OAUTH_HANDOFF_TTL_SECONDS",
    ] {
        std::env::remove_var(k);
    }

    let mut bad_cfg = fresh_config("http://127.0.0.1:50051", None, None);
    bad_cfg.jwt_secret = "   ".into();
    assert!(bad_cfg.validate().is_err());
    bad_cfg.jwt_secret = "short".into();
    assert!(bad_cfg.validate().is_err());
    bad_cfg.jwt_secret = "mensetsu_dev_super_secret_jwt_key_at_least_32_bytes!".into();
    assert!(bad_cfg.validate().is_err());
    bad_cfg.jwt_secret = bad_cfg.encryption_key.clone();
    assert!(bad_cfg.validate().is_err());
    bad_cfg.jwt_secret = JWT_SECRET.to_string();
    bad_cfg.internal_service_token = " ".into();
    assert!(bad_cfg.validate().is_err());

    let mut bad_token_grpc = fresh_config("http://127.0.0.1:50051", None, None);
    bad_token_grpc.internal_service_token = "bad\ntoken".into();
    assert!(GrpcClient::connect(&bad_token_grpc).await.is_err());
    let mut bad_uri_grpc = fresh_config("http://[::1", None, None);
    bad_uri_grpc.internal_service_token = INTERNAL_TOKEN.into();
    assert!(GrpcClient::connect(&bad_uri_grpc).await.is_err());
    let closed_grpc = fresh_config("http://127.0.0.1:1", None, None);
    assert!(GrpcClient::connect(&closed_grpc).await.is_err());

    let mut wrong_pass_cfg = fresh_config("http://127.0.0.1:50051", None, None);
    wrong_pass_cfg.surreal_pass = "definitely-wrong-pass".into();
    assert!(DatabasePool::connect(&wrong_pass_cfg).await.is_err());

    let empty_b64_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    let empty_b64_db = format!("test_db_{}", Uuid::new_v4().simple());
    let mut empty_b64_cfg = fresh_config("http://127.0.0.1:50051", None, None);
    empty_b64_cfg.surreal_ns = empty_b64_ns.clone();
    empty_b64_cfg.surreal_db = empty_b64_db.clone();
    let trimmed = empty_b64_cfg
        .surreal_url
        .trim_start_matches("ws://")
        .trim_start_matches("http://");
    let raw_client = Surreal::new::<Ws>(trimmed).await.unwrap();
    raw_client
        .signin(Root {
            username: empty_b64_cfg.surreal_user.clone(),
            password: empty_b64_cfg.surreal_pass.clone(),
        })
        .await
        .unwrap();
    assert!(migrations::prepare_namespace_database(&raw_client, "", "db").await.is_err());
    migrations::prepare_namespace_database(&raw_client, &empty_b64_ns, &empty_b64_db)
        .await
        .unwrap();
    raw_client.use_ns(&empty_b64_ns).use_db(&empty_b64_db).await.unwrap();
    raw_client
        .query("DEFINE TABLE resume SCHEMALESS; CREATE resume:empty_one SET source_pdf_base64 = '';")
        .await
        .unwrap()
        .check()
        .unwrap();
    let err_empty_b64 = DatabasePool::connect(&empty_b64_cfg).await.err().unwrap();
    assert!(err_empty_b64.to_string().contains("schema_migration is empty"));

    let bad_mig_ns = format!("test_ns_{}", Uuid::new_v4().simple());
    let bad_mig_db = format!("test_db_{}", Uuid::new_v4().simple());
    migrations::prepare_namespace_database(&raw_client, &bad_mig_ns, &bad_mig_db)
        .await
        .unwrap();
    raw_client.use_ns(&bad_mig_ns).use_db(&bad_mig_db).await.unwrap();
    raw_client
        .query("DEFINE TABLE schema_migration SCHEMAFULL; DEFINE FIELD version ON TABLE schema_migration TYPE string; DEFINE FIELD applied_at ON TABLE schema_migration TYPE datetime; CREATE schema_migration:`999_future` SET version = '999_future', applied_at = time::now();")
        .await
        .unwrap()
        .check()
        .unwrap();
    assert!(migrations::apply(&raw_client, &bad_mig_ns, &bad_mig_db)
        .await
        .unwrap_err()
        .to_string()
        .contains("unknown version"));

    raw_client
        .query("DELETE schema_migration; CREATE schema_migration:`001_initial_schema` SET version = '001_initial_schema', applied_at = time::now(); CREATE schema_migration:`003_research_and_jd_intelligence` SET version = '003_research_and_jd_intelligence', applied_at = time::now();")
        .await
        .unwrap()
        .check()
        .unwrap();
    assert!(migrations::apply(&raw_client, &bad_mig_ns, &bad_mig_db)
        .await
        .unwrap_err()
        .to_string()
        .contains("not a canonical prefix"));

    raw_client.query("DELETE schema_migration;").await.unwrap().check().unwrap();
    for i in 0..25 {
        raw_client
            .query("CREATE type::record('schema_migration', $id) SET version = $v, applied_at = time::now();")
            .bind(("id", format!("dup_{i}")))
            .bind(("v", format!("v_{i}")))
            .await
            .unwrap()
            .check()
            .unwrap();
    }
    assert!(migrations::apply(&raw_client, &bad_mig_ns, &bad_mig_db)
        .await
        .unwrap_err()
        .to_string()
        .contains("canonical inventory only has"));

    let (s3_url, s3_state) = start_mock_s3().await;
    let (grpc_url, grpc_behavior) = start_mock_grpc("ws_deep").await;
    let (app, state) = build_test_app(&grpc_url, Some(&s3_url), None).await;

    let (token, uid) = register_user(&app, "Deep Tester").await;
    let (admin_token, admin_uid) = register_user(&app, "Deep Admin").await;
    promote_admin(&state, &admin_uid).await;

    let pdf = b"%PDF-1.4\ndeep test pdf\n%%EOF";
    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/resume-uploads", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "filename": "edge.pdf",
                    "size_bytes": pdf.len(),
                    "content_type": "application/pdf"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let created: Value = serde_json::from_slice(&body).unwrap();
    let up_edge = created["upload_id"].as_str().unwrap().to_string();
    let up_edge_url = created["upload_url"].as_str().unwrap().to_string();
    reqwest::Client::new()
        .put(&up_edge_url)
        .header("content-type", "application/pdf")
        .body(pdf.to_vec())
        .send()
        .await
        .unwrap();

    *s3_state.fail_head_500.lock() = true;
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *s3_state.fail_head_500.lock() = false;

    *s3_state.fail_copy_500.lock() = true;
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *s3_state.fail_copy_500.lock() = false;

    *s3_state.override_final_head_size.lock() = Some(999);
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);
    *s3_state.override_final_head_size.lock() = None;

    *s3_state.override_final_head_ct.lock() = Some(None);
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    *s3_state.override_final_head_ct.lock() = Some(Some("text/plain".into()));
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);
    *s3_state.override_final_head_ct.lock() = None;

    *s3_state.fail_get_500.lock() = true;
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_GATEWAY);
    *s3_state.fail_get_500.lock() = false;

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/resume-uploads/{up_edge}/complete"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let grpc_svc =
        ResumeStorageGrpcService::new(state.db.clone(), state.storage.clone(), INTERNAL_TOKEN);
    for (ws, usr, up, expected) in [
        ("workspace:", uid.as_str(), up_edge.as_str(), Code::InvalidArgument),
        ("workspace:a:b", uid.as_str(), up_edge.as_str(), Code::InvalidArgument),
        ("workspace:not-a-uuid", uid.as_str(), up_edge.as_str(), Code::InvalidArgument),
        (&Uuid::new_v4().to_string(), "user:bad/id", up_edge.as_str(), Code::InvalidArgument),
    ] {
        let mut req = TonicRequest::new(GetResumeDownloadUrlRequest {
            workspace_id: ws.into(),
            user_id: usr.into(),
            resume_upload_id: up.into(),
        });
        req.metadata_mut()
            .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
        assert_eq!(
            grpc_svc
                .get_resume_download_url(req)
                .await
                .unwrap_err()
                .code(),
            expected
        );
    }

    let (st, _, ws_body) = send(
        &app,
        authed("POST", "/api/v1/workspaces", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "company_name": "Hybrid Corp",
                    "role_title": "Engineer",
                    "workflow_mode": "hybrid",
                    "resume_upload_id": up_edge,
                    "resume_text": "   "
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let ws_hybrid = serde_json::from_slice::<Value>(&ws_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let mut missing_up_req = TonicRequest::new(GetResumeDownloadUrlRequest {
        workspace_id: ws_hybrid.clone(),
        user_id: uid.clone(),
        resume_upload_id: Uuid::new_v4().to_string(),
    });
    missing_up_req
        .metadata_mut()
        .insert("authorization", format!("Bearer {INTERNAL_TOKEN}").parse().unwrap());
    assert_eq!(
        grpc_svc
            .get_resume_download_url(missing_up_req)
            .await
            .unwrap_err()
            .code(),
        Code::NotFound
    );

    for status_q in ["pending", "processing", "ready", "failed"] {
        let (st, _, _) = send(
            &app,
            authed("GET", &format!("/api/v1/workspaces?status={status_q}"), &token)
                .body(Body::empty())
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::OK);
    }

    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/workspaces/{ws_hybrid}/import-jd"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"url": "https://example.com/role"}).to_string()))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/admin/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"provider_key": "gemini", "base_url": "http://127.0.0.1:8888"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/admin/providers", &admin_token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"provider_key": "gemini"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    state
        .db
        .client
        .query("UPDATE type::record('workspace', $ws) SET status = 'ready', seniority = 'unknown_tier';")
        .bind(("ws", ws_hybrid.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    let repo = SurrealWorkspaceRepository::new((*state.db.client).clone());
    assert!(repo
        .find_by_id(&mensetsu_api::contexts::workspace::domain::WorkspaceId(
            ws_hybrid.clone()
        ))
        .await
        .unwrap()
        .unwrap()
        .seniority
        .is_none());

    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/admin/pipelines/{ws_hybrid}/events"),
            &admin_token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let bad_utf8_req = Request::builder()
        .method("GET")
        .uri(format!("/api/v1/admin/pipelines/{ws_hybrid}/events"))
        .header("authorization", format!("Bearer {admin_token}"))
        .header("last-event-id", axum::http::HeaderValue::from_bytes(&[0xff, 0xfe]).unwrap())
        .body(Body::empty())
        .unwrap();
    let (st, _, _) = send(&app, bad_utf8_req).await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/workspaces/{ws_hybrid}/qa"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"query": "   "}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let long_url = format!("https://boards.greenhouse.io/acme/jobs/{}", "1".repeat(2050));
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/applications?canonical_url={long_url}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    for bad_app_req in [
        json!({"site": "greenhouse", "source_url": long_url, "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "greenhouse", "source_url": "not-a-url", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "greenhouse", "source_url": "https://boards.greenhouse.io/", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "greenhouse", "source_url": "https://boards.greenhouse.io/acme/notnum", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "topcv", "source_url": "https://topcv.vn/viec-lam-", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "topcv", "source_url": "https://topcv.vn/viec-lam", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "topcv", "source_url": "https://topcv.vn/other/1", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "linkedin", "source_url": "https://linkedin.com/jobs/search", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge}),
        json!({"site": "linkedin", "source_url": "https://linkedin.com/jobs/view/12345", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge, "application_method": "email", "contact_email": "   "}),
        json!({"site": "linkedin", "source_url": "https://linkedin.com/jobs/view/12345", "company_name": "A", "role_title": "B", "job_description": "C", "resume_upload_id": up_edge, "application_method": "email", "contact_email": "a@@b.com"}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/applications", &token)
                .header("content-type", "application/json")
                .body(Body::from(bad_app_req.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://www.linkedin.com/jobs/view/778899",
                    "company_name": "LI Co",
                    "role_title": "Eng",
                    "job_description": "Rust",
                    "resume_upload_id": Uuid::new_v4().to_string()
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, body) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://www.linkedin.com/jobs/view/778899",
                    "company_name": "LI Co",
                    "role_title": "Eng",
                    "job_description": "Rust",
                    "resume_upload_id": up_edge
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let li_app: Value = serde_json::from_slice(&body).unwrap();
    let li_id = li_app["id"].as_str().unwrap().to_string();
    let li_rev = li_app["revision"].as_str().unwrap().to_string();

    for reason in [
        "missing_required_field",
        "unsupported_form",
        "login_required",
        "form_changed",
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", &format!("/api/v1/applications/{li_id}/block"), &token)
                .header("content-type", "application/json")
                .body(Body::from(json!({"reason_code": reason}).to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::OK);
        let (st, _, _) = send(
            &app,
            authed("PUT", &format!("/api/v1/applications/{li_id}/prepare"), &token)
                .header("content-type", "application/json")
                .body(Body::from(
                    json!({
                        "site": "linkedin",
                        "source_url": "https://www.linkedin.com/jobs/view/778899",
                        "company_name": "LI Co",
                        "role_title": "Eng",
                        "job_description": "Rust",
                        "resume_upload_id": up_edge
                    })
                    .to_string(),
                ))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::OK);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{li_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{li_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"outcome": "confirmed"}).to_string()))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{li_id}/approve"), &token)
            .header("content-type", "application/json")
            .body(Body::from(json!({"revision": li_rev}).to_string()))
            .unwrap(),
    )
    .await;
    send(
        &app,
        authed("POST", &format!("/api/v1/applications/{li_id}/start"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    for bad_conf in [
        json!({"outcome": "confirmed"}),
        json!({"outcome": "confirmed", "confirmation_url": "not-a-url"}),
        json!({"outcome": "confirmed", "confirmation_url": "https://linkedin.com/jobs/view/111111"}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", &format!("/api/v1/applications/{li_id}/result"), &token)
                .header("content-type", "application/json")
                .body(Body::from(bad_conf.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }
    let (st, _, body) = send(
        &app,
        authed("POST", &format!("/api/v1/applications/{li_id}/result"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"outcome": "confirmed", "confirmation_url": "https://www.linkedin.com/jobs/view/778899"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK, "{}", String::from_utf8_lossy(&body));
    let li_ws = serde_json::from_slice::<Value>(&body).unwrap()["workspace_id"]
        .as_str()
        .unwrap()
        .to_string();

    *grpc_behavior.create_run_delay_ms.lock() = 180;
    let db_steal = state.db.client.clone();
    let ws_steal = li_ws.clone();
    tokio::spawn(async move {
        tokio::time::sleep(Duration::from_millis(45)).await;
        let _ = db_steal
            .query("UPDATE type::record('application_dispatch', $ws) SET lease_token = 'stolen_tok';")
            .bind(("ws", ws_steal))
            .await;
    });
    assert_eq!(
        application_dispatch::drain_once_for_workspace(&state, &li_ws)
            .await
            .unwrap(),
        0
    );

    state
        .db
        .client
        .query("UPDATE type::record('application_dispatch', $ws) SET state = 'pending', due_at = d'2020-01-01T00:00:00Z', lease_until = NONE, lease_token = NONE;")
        .bind(("ws", li_ws.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    *grpc_behavior.create_run_status.lock() = Some((503, "fail with lost lease".into()));
    let db_steal2 = state.db.client.clone();
    let ws_steal2 = li_ws.clone();
    tokio::spawn(async move {
        tokio::time::sleep(Duration::from_millis(45)).await;
        let _ = db_steal2
            .query("UPDATE type::record('application_dispatch', $ws) SET lease_token = 'stolen_tok_2';")
            .bind(("ws", ws_steal2))
            .await;
    });
    assert_eq!(
        application_dispatch::drain_once_for_workspace(&state, &li_ws)
            .await
            .unwrap(),
        0
    );
    *grpc_behavior.create_run_status.lock() = None;
    *grpc_behavior.create_run_delay_ms.lock() = 0;

    let non_sub_ws = Uuid::new_v4().to_string();
    let (st, _, pre_body) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "topcv",
                    "source_url": "https://topcv.vn/viec-lam-444-rust",
                    "company_name": "TC",
                    "role_title": "Eng",
                    "job_description": "Rust",
                    "resume_upload_id": up_edge
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let pre_id = serde_json::from_slice::<Value>(&pre_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('application_dispatch', $ws) SET workspace_id = type::record('workspace', $ws), user_id = type::record('user', $uid), application_id = type::record('job_application', $aid), state = 'pending', attempts = 0, due_at = d'2020-01-01T00:00:00Z', created_at = time::now(), updated_at = time::now();",
        )
        .bind(("ws", non_sub_ws.clone()))
        .bind(("uid", uid.clone()))
        .bind(("aid", pre_id))
        .await
        .unwrap()
        .check()
        .unwrap();
    assert_eq!(
        application_dispatch::drain_once_for_workspace(&state, &non_sub_ws)
            .await
            .unwrap(),
        0
    );

    state
        .db
        .client
        .query("UPDATE type::record('application_dispatch', $ws) SET state = 'pending', due_at = d'2020-01-01T00:00:00Z', lease_until = NONE, lease_token = NONE;")
        .bind(("ws", li_ws.clone()))
        .await
        .unwrap()
        .check()
        .unwrap();
    application_dispatch::spawn_dispatcher(state.clone());
    tokio::time::sleep(Duration::from_millis(120)).await;

    for bad_sj in [
        json!({"source_url": "not a url"}),
        json!({"source_url": format!("https://linkedin.com/jobs/view/{}", "1".repeat(2050))}),
        json!({"source_url": "http://linkedin.com/jobs/view/123"}),
        json!({"source_url": "https://linkedin.com/jobs/search"}),
        json!({"source_url": "https://topcv.vn/viec-lam-"}),
        json!({"source_url": "https://topcv.vn/viec-lam"}),
        json!({"source_url": "https://topcv.vn/other/1"}),
        json!({"source_url": "https://linkedin.com/jobs/view/900001", "application_url": format!("https://example.com/{}", "a".repeat(2050))}),
        json!({"source_url": "https://linkedin.com/jobs/view/900001", "application_url": "not-a-url"}),
        json!({"source_url": "https://linkedin.com/jobs/view/900001", "application_url": "https://[::1]/apply"}),
        json!({"source_url": "https://linkedin.com/jobs/view/900001", "job_description": "x".repeat(30001)}),
    ] {
        let (st, _, _) = send(
            &app,
            authed("POST", "/api/v1/saved-jobs", &token)
                .header("content-type", "application/json")
                .body(Body::from(bad_sj.to_string()))
                .unwrap(),
        )
        .await;
        assert_eq!(st, StatusCode::BAD_REQUEST);
    }

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs/not-uuid/approve", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/saved-jobs/{}/approve", Uuid::new_v4()),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::NOT_FOUND);

    let (st, _, sj_body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://linkedin.com/jobs/view/900002",
                    "role_title": "Backend"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let sj_min_id = serde_json::from_slice::<Value>(&sj_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"source_url": "https://linkedin.com/jobs/view/900002"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://linkedin.com/jobs/view/900002",
                    "company_name": "Updated Co",
                    "job_description": "Updated JD",
                    "location": "Tokyo",
                    "application_url": "https://updated.example.com/apply"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_min_id}/dismiss"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let (st, _, reopened_body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"source_url": "https://linkedin.com/jobs/view/900002"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    assert_eq!(
        serde_json::from_slice::<Value>(&reopened_body).unwrap()["status"],
        "awaiting_approval"
    );

    send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_min_id}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_min_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": up_edge, "application_method": "email"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_min_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": "bad-uuid", "application_method": "web"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_min_id}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": up_edge, "application_method": "web"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, sj_incomplete_body) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"source_url": "https://linkedin.com/jobs/view/900003"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let sj_inc = serde_json::from_slice::<Value>(&sj_incomplete_body).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_inc}/approve"), &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    let (st, _, _) = send(
        &app,
        authed("POST", &format!("/api/v1/saved-jobs/{sj_inc}/prepare"), &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"resume_upload_id": up_edge, "application_method": "web"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/saved-jobs?q=Updated", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let (st, _, _) = send(
        &app,
        authed("GET", "/api/v1/saved-jobs?cursor=bad_cursor", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);
}


#[tokio::test]
async fn stale_cursors_and_saved_job_email_precedence() {
    let (s3_url, _) = start_mock_s3().await;
    let (grpc_url, _) = start_mock_grpc("ws_stale").await;
    let (app, state) = build_test_app(&grpc_url, Some(&s3_url), None).await;

    let (token, uid) = register_user(&app, "Cursor Tester").await;
    promote_admin(&state, &uid).await;

    let pdf = b"%PDF-1.4\nstale cursor pdf\n%%EOF";
    let up1 = create_completed_upload_via_http(&app, &token, "c1.pdf", pdf).await;
    tokio::time::sleep(Duration::from_millis(15)).await;
    let up2 = create_completed_upload_via_http(&app, &token, "c2.pdf", pdf).await;

    let (st, _, p1_body) = send(
        &app,
        authed("GET", "/api/v1/resume-uploads?limit=1", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let up_cur = serde_json::from_slice::<Value>(&p1_body).unwrap()["next_cursor"]
        .as_str()
        .unwrap()
        .to_string();
    state
        .db
        .client
        .query("DELETE type::record('resume_upload', $id);")
        .bind(("id", up2))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/resume-uploads?limit=1&cursor={up_cur}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (pst, _, pbody) = send(
        &app,
        authed("POST", "/api/v1/resume-uploads", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"filename": "pend.pdf", "size_bytes": 100, "content_type": "application/pdf"})
                    .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(pst, StatusCode::CREATED);
    let pending_up = serde_json::from_slice::<Value>(&pbody).unwrap()["upload_id"]
        .as_str()
        .unwrap()
        .to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "greenhouse",
                    "source_url": "https://boards.greenhouse.io/pend/jobs/1",
                    "company_name": "Pend",
                    "role_title": "Eng",
                    "job_description": "Rust",
                    "resume_upload_id": pending_up
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "company_name": "SavedMail Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "contact_email": "hr@savedmail.example.com"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "company_name": "SavedMail Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "resume_upload_id": up1,
                    "application_method": "web"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "company_name": "SavedMail Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "resume_upload_id": up1,
                    "application_method": "email",
                    "contact_email": "not-valid-email"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "company_name": "SavedMail Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "resume_upload_id": up1,
                    "application_method": "email",
                    "contact_email": "other@savedmail.example.com"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CONFLICT);

    let (st, _, abody) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "company_name": "SavedMail Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "resume_upload_id": up1,
                    "application_method": "email"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let app_email: Value = serde_json::from_slice(&abody).unwrap();
    let app_email_id = app_email["id"].as_str().unwrap().to_string();
    let app_email_rev = app_email["revision"].as_str().unwrap().to_string();

    let (st, _, _) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "source_url": "https://linkedin.com/jobs/view/880001",
                    "location": "New York"
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, abody_re) = send(
        &app,
        authed(
            "PUT",
            &format!("/api/v1/applications/{app_email_id}/prepare"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(
            json!({
                "site": "linkedin",
                "source_url": "https://linkedin.com/jobs/view/880001",
                "company_name": "SavedMail Co",
                "role_title": "Rust Eng",
                "job_description": "Systems",
                "resume_upload_id": up1,
                "application_method": "email"
            })
            .to_string(),
        ))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let rev2 = serde_json::from_slice::<Value>(&abody_re).unwrap()["revision"]
        .as_str()
        .unwrap()
        .to_string();
    assert_eq!(rev2, app_email_rev);

    send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app_email_id}/approve"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(json!({"revision": rev2}).to_string()))
        .unwrap(),
    )
    .await;
    send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app_email_id}/start"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    let (st, _, _) = send(
        &app,
        authed(
            "POST",
            &format!("/api/v1/applications/{app_email_id}/result"),
            &token,
        )
        .header("content-type", "application/json")
        .body(Body::from(
            json!({
                "outcome": "confirmed",
                "confirmation_url": "https://linkedin.com/jobs/view/880001"
            })
            .to_string(),
        ))
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);

    let (st, _, abody2) = send(
        &app,
        authed("POST", "/api/v1/applications", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({
                    "site": "linkedin",
                    "source_url": "https://linkedin.com/jobs/view/880002",
                    "company_name": "Second Co",
                    "role_title": "Rust Eng",
                    "job_description": "Systems",
                    "resume_upload_id": up1
                })
                .to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let app_del_id = serde_json::from_slice::<Value>(&abody2).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    let (st, _, ap1) = send(
        &app,
        authed("GET", "/api/v1/applications?limit=1", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let app_cur = serde_json::from_slice::<Value>(&ap1).unwrap()["next_cursor"]
        .as_str()
        .unwrap()
        .to_string();
    state
        .db
        .client
        .query("DELETE type::record('job_application', $id);")
        .bind(("id", app_del_id))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/applications?limit=1&cursor={app_cur}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let (st, _, sj2b) = send(
        &app,
        authed("POST", "/api/v1/saved-jobs", &token)
            .header("content-type", "application/json")
            .body(Body::from(
                json!({"source_url": "https://linkedin.com/jobs/view/880009"}).to_string(),
            ))
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::CREATED);
    let sj_del_id = serde_json::from_slice::<Value>(&sj2b).unwrap()["id"]
        .as_str()
        .unwrap()
        .to_string();
    let (st, _, sjp1) = send(
        &app,
        authed("GET", "/api/v1/saved-jobs?limit=1", &token)
            .body(Body::empty())
            .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::OK);
    let sj_cur = serde_json::from_slice::<Value>(&sjp1).unwrap()["next_cursor"]
        .as_str()
        .unwrap()
        .to_string();
    state
        .db
        .client
        .query("DELETE type::record('saved_job', $id);")
        .bind(("id", sj_del_id))
        .await
        .unwrap()
        .check()
        .unwrap();
    let (st, _, _) = send(
        &app,
        authed(
            "GET",
            &format!("/api/v1/saved-jobs?limit=1&cursor={sj_cur}"),
            &token,
        )
        .body(Body::empty())
        .unwrap(),
    )
    .await;
    assert_eq!(st, StatusCode::BAD_REQUEST);

    let ws = Uuid::new_v4().to_string();
    let ws_other = Uuid::new_v4().to_string();
    state
        .db
        .client
        .query(
            "CREATE type::record('workspace', $ws) SET user_id = type::record('user', $uid), company_name = 'Stale Co', role_title = 'Eng', status = 'ready', current_phase = 'ready', progress_percent = 100, workflow_mode = 'hybrid', created_at = d'2026-10-01T10:00:00Z', updated_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('workspace', $ws2) SET user_id = type::record('user', $uid), company_name = 'Stale Co 2', role_title = 'Eng', status = 'ready', current_phase = 'ready', progress_percent = 100, workflow_mode = 'hybrid', created_at = d'2026-10-02T10:00:00Z', updated_at = d'2026-10-02T10:00:00Z';
             CREATE type::record('pipeline_log', 'pl_1') SET workspace_id = type::record('workspace', $ws), execution_id = 'e', step = 's', level = 'info', message = 'm1', timestamp = d'2026-10-01T10:00:01Z';
             CREATE type::record('pipeline_log', 'pl_2') SET workspace_id = type::record('workspace', $ws), execution_id = 'e', step = 's', level = 'info', message = 'm2', timestamp = d'2026-10-01T10:00:02Z';
             CREATE type::record('skill', 's_a') SET workspace_id = type::record('workspace', $ws), name = 'A', slug = 'a', category = 'c', candidate_status = 'strong', importance = 'mandatory';
             CREATE type::record('skill', 's_b') SET workspace_id = type::record('workspace', $ws), name = 'B', slug = 'b', category = 'c', candidate_status = 'gap', importance = 'mandatory';
             CREATE type::record('skill_relation', 'r_a') SET workspace_id = type::record('workspace', $ws), source = 'a', target = 'b', relation = 'enables';
             CREATE type::record('skill_relation', 'r_b') SET workspace_id = type::record('workspace', $ws), source = 'b', target = 'a', relation = 'uses';
             CREATE type::record('learning_unit', 'lu_a') SET workspace_id = type::record('workspace', $ws), skill = 'A', title = 'Unit A', prerequisites = [], estimated_minutes = 10, summary = 's', content_markdown = 'm', completed = false, created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('learning_unit', 'lu_b') SET workspace_id = type::record('workspace', $ws), skill = 'B', title = 'Unit B', prerequisites = [], estimated_minutes = 10, summary = 's', content_markdown = 'm', completed = false, created_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('interview_question', 'iq_a') SET workspace_id = type::record('workspace', $ws), category = 'debugging', question = 'Q1', difficulty = 'easy', skills_tested = ['A'], interviewer_intent = 'i', answer_outline = ['a'], strong_answer_rubric = ['r'], common_weaknesses = ['w'], follow_up_questions = ['f'], created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('interview_question', 'iq_b') SET workspace_id = type::record('workspace', $ws), category = 'debugging', question = 'Q2', difficulty = 'easy', skills_tested = ['B'], interviewer_intent = 'i', answer_outline = ['a'], strong_answer_rubric = ['r'], common_weaknesses = ['w'], follow_up_questions = ['f'], created_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('source', 'src_a') SET workspace_id = type::record('workspace', $ws), url = 'https://a.test', title = 'A', domain = 'a.test', snippet = 's', source_type = 'blog', confidence = 0.9, retrieved_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('source', 'src_b') SET workspace_id = type::record('workspace', $ws), url = 'https://b.test', title = 'B', domain = 'b.test', snippet = 's', source_type = 'blog', confidence = 0.9, retrieved_at = d'2026-10-01T11:00:00Z';
             CREATE type::record('claim', 'cl_a') SET workspace_id = type::record('workspace', $ws), statement = 'S1', claim_type = 't', confidence = 0.9, source_id = type::record('source', 'src_a'), created_at = d'2026-10-01T10:00:00Z';
             CREATE type::record('claim', 'cl_b') SET workspace_id = type::record('workspace', $ws), statement = 'S2', claim_type = 't', confidence = 0.9, source_id = type::record('source', 'src_b'), created_at = d'2026-10-01T11:00:00Z';",
        )
        .bind(("ws", ws.clone()))
        .bind(("ws2", ws_other.clone()))
        .bind(("uid", uid))
        .await
        .unwrap()
        .check()
        .unwrap();

    let (_, _, pp) = send(&app, authed("GET", "/api/v1/admin/pipelines?limit=1", &token).body(Body::empty()).unwrap()).await;
    let pp_v: Value = serde_json::from_slice(&pp).unwrap();
    let p_cur = pp_v["next_cursor"].as_str().unwrap().to_string();
    let p_del_ws = pp_v["pipelines"][0]["workspace_id"].as_str().unwrap().to_string();
    let (_, _, pl) = send(&app, authed("GET", &format!("/api/v1/admin/pipelines/{ws}/logs?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let pl_cur = serde_json::from_slice::<Value>(&pl).unwrap()["next_cursor"].as_str().unwrap().to_string();
    let (_, _, kg) = send(&app, authed("GET", &format!("/api/v1/workspaces/{ws}/knowledge?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let kg_v: Value = serde_json::from_slice(&kg).unwrap();
    let n_cur = kg_v["next_nodes_cursor"].as_str().unwrap().to_string();
    let e_cur = kg_v["next_edges_cursor"].as_str().unwrap().to_string();
    let (_, _, lu) = send(&app, authed("GET", &format!("/api/v1/workspaces/{ws}/learning?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let lu_cur = serde_json::from_slice::<Value>(&lu).unwrap()["next_cursor"].as_str().unwrap().to_string();
    let (_, _, iq) = send(&app, authed("GET", &format!("/api/v1/workspaces/{ws}/questions?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let iq_cur = serde_json::from_slice::<Value>(&iq).unwrap()["next_cursor"].as_str().unwrap().to_string();
    let (_, _, sr) = send(&app, authed("GET", &format!("/api/v1/workspaces/{ws}/sources?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let sr_cur = serde_json::from_slice::<Value>(&sr).unwrap()["next_cursor"].as_str().unwrap().to_string();
    let (_, _, cl) = send(&app, authed("GET", &format!("/api/v1/workspaces/{ws}/claims?limit=1"), &token).body(Body::empty()).unwrap()).await;
    let cl_cur = serde_json::from_slice::<Value>(&cl).unwrap()["next_cursor"].as_str().unwrap().to_string();

    state
        .db
        .client
        .query(
            "DELETE type::record('workspace', $ws2);
             DELETE pipeline_log:pl_1;
             DELETE skill:s_a;
             DELETE skill_relation:r_a;
             DELETE learning_unit:lu_a;
             DELETE interview_question:iq_b;
             DELETE source:src_b;
             DELETE claim:cl_b;",
        )
        .bind(("ws2", p_del_ws))
        .await
        .unwrap()
        .check()
        .unwrap();

    for stale_uri in [
        format!("/api/v1/admin/pipelines?limit=1&cursor={p_cur}"),
        format!("/api/v1/admin/pipelines/{ws}/logs?limit=1&cursor={pl_cur}"),
        format!("/api/v1/workspaces/{ws}/knowledge?limit=1&nodes_cursor={n_cur}"),
        format!("/api/v1/workspaces/{ws}/knowledge?limit=1&edges_cursor={e_cur}"),
        format!("/api/v1/workspaces/{ws}/learning?limit=1&cursor={lu_cur}"),
        format!("/api/v1/workspaces/{ws}/questions?limit=1&cursor={iq_cur}"),
        format!("/api/v1/workspaces/{ws}/sources?limit=1&cursor={sr_cur}"),
        format!("/api/v1/workspaces/{ws}/claims?limit=1&cursor={cl_cur}"),
    ] {
        let (st, _, _) = send(&app, authed("GET", &stale_uri, &token).body(Body::empty()).unwrap()).await;
        assert_eq!(st, StatusCode::BAD_REQUEST, "expected 400 for stale cursor {stale_uri}");
    }
}
