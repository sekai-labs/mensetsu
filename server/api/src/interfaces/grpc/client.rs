pub mod proto {
    pub mod control {
        tonic::include_proto!("mensetsu.control.v1");
    }
    pub mod streaming {
        tonic::include_proto!("mensetsu.streaming.v1");
    }
    pub mod health {
        tonic::include_proto!("grpc.health.v1");
    }
    pub mod resume {
        tonic::include_proto!("mensetsu.resume.v1");
    }
    pub mod tutor {
        tonic::include_proto!("mensetsu.tutor.v1");
    }
}

use std::sync::Arc;
use std::time::Duration;

use axum::response::sse::Event;
use dashmap::DashMap;
use serde::de::DeserializeOwned;
use serde::Serialize;
use tokio::sync::{mpsc, Mutex, RwLock};
use tokio_stream::wrappers::ReceiverStream;
use tokio_stream::{Stream, StreamExt};
use tonic::metadata::{Ascii, MetadataValue};
use tonic::transport::Endpoint;
use uuid::Uuid;

use crate::interfaces::http::workflow_dtos::*;
use crate::shared::config::AppConfig;
use crate::shared::error::{AppError, Result};

pub use proto::control::*;
pub use proto::streaming::*;

#[derive(Debug, Clone, Serialize)]
pub struct CreateRunPayload {
    pub workspace_id: String,
    pub user_id: String,
    pub workflow_id: String,
    pub company_name: String,
    pub role_title: String,
    pub company_urls: Vec<String>,
    pub resume_text: String,
    pub resume_upload_id: Option<String>,
    pub resume_filename: Option<String>,
    pub job_description: String,
    pub jd_url: Option<String>,
    pub seniority: Option<String>,
    pub user_prompt: Option<String>,
    pub workflow_mode: Option<String>,
    pub llm_config: Option<serde_json::Value>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ResumePlanPayload {
    pub prompt: String,
    pub llm_config: Option<serde_json::Value>,
}

#[derive(Clone)]
pub struct GrpcClient {
    command_tx: Arc<RwLock<mpsc::Sender<ControlCommand>>>,
    pending_requests: Arc<DashMap<String, mpsc::Sender<ControlDataEnvelope>>>,
    streaming_endpoint: Endpoint,
    auth_header_value: MetadataValue<Ascii>,
    reconnect_lock: Arc<Mutex<()>>,
}

impl GrpcClient {
    /// Builds a gRPC client and opens the persistent bidirectional control stream
    /// to the Intelligence service used for all request/response commands.
    ///
    /// # Arguments
    /// - `config`: application configuration providing `INTELLIGENCE_GRPC_ENDPOINT`
    ///   and the `INTERNAL_SERVICE_TOKEN` used as the bearer credential.
    ///
    /// # Returns
    /// A connected client with an established control stream and shared pending-request map.
    ///
    /// # Errors
    /// Returns an error if configuration validation fails, the endpoint URL or
    /// auth metadata is malformed, or the initial connection/stream setup fails.
    pub async fn connect(config: &AppConfig) -> Result<Self> {
        config.validate().map_err(AppError::Internal)?;

        let auth_str = format!("Bearer {}", config.internal_service_token);
        let auth_header_value: MetadataValue<Ascii> = auth_str
            .parse()
            .map_err(|e| AppError::Internal(format!("Invalid INTERNAL_SERVICE_TOKEN: {e}")))?;

        let endpoint_str = if config.intelligence_grpc_url.starts_with("http://")
            || config.intelligence_grpc_url.starts_with("https://")
        {
            config.intelligence_grpc_url.clone()
        } else {
            format!("http://{}", config.intelligence_grpc_url)
        };

        let endpoint = Endpoint::from_shared(endpoint_str.clone())
            .map_err(|e| AppError::Internal(format!("Invalid INTELLIGENCE_GRPC_ENDPOINT: {e}")))?
            .connect_timeout(Duration::from_secs(10));

        let pending_requests: Arc<DashMap<String, mpsc::Sender<ControlDataEnvelope>>> =
            Arc::new(DashMap::new());
        let command_tx =
            Self::open_control_channel(&endpoint, &auth_header_value, &pending_requests).await?;

        Ok(Self {
            command_tx: Arc::new(RwLock::new(command_tx)),
            pending_requests,
            streaming_endpoint: endpoint,
            auth_header_value,
            reconnect_lock: Arc::new(Mutex::new(())),
        })
    }

    /// Establishes one bidirectional `StreamControl` channel and spawns a reader
    /// task that routes response envelopes to their waiting callers by correlation ID.
    ///
    /// # Arguments
    /// - `endpoint`: streaming endpoint to connect to.
    /// - `auth_header_value`: bearer metadata attached to every request.
    /// - `pending_requests`: shared map from correlation ID to the sender awaiting the response.
    ///
    /// # Returns
    /// The sender half of the command channel feeding the newly opened stream.
    ///
    /// # Errors
    /// Returns an error when the TCP/TLS connection or the initial `stream_control`
    /// handshake fails.
    async fn open_control_channel(
        endpoint: &Endpoint,
        auth_header_value: &MetadataValue<Ascii>,
        pending_requests: &Arc<DashMap<String, mpsc::Sender<ControlDataEnvelope>>>,
    ) -> Result<mpsc::Sender<ControlCommand>> {
        let channel = endpoint.connect().await.map_err(|e| {
            AppError::ExternalService(format!(
                "Failed to connect to Intelligence gRPC service: {e}"
            ))
        })?;
        let (command_tx, command_rx) = mpsc::channel::<ControlCommand>(256);
        let mut control_client =
            proto::control::data_control_service_client::DataControlServiceClient::with_interceptor(
                channel,
                {
                    let auth_val = auth_header_value.clone();
                    move |mut req: tonic::Request<()>| {
                        req.metadata_mut().insert("authorization", auth_val.clone());
                        Ok(req)
                    }
                },
            );
        let out_stream = ReceiverStream::new(command_rx);
        let response_stream = control_client
            .stream_control(tonic::Request::new(out_stream))
            .await
            .map_err(|e| {
                AppError::ExternalService(format!(
                    "Failed to establish DataControl gRPC stream: {e}"
                ))
            })?
            .into_inner();
        let pending_map = pending_requests.clone();
        tokio::spawn(async move {
            let mut stream = response_stream;
            while let Some(res) = stream.next().await {
                match res {
                    Ok(envelope) => {
                        let corr_id = envelope.correlation_id.clone();
                        let is_end = envelope.is_end_of_stream;
                        if let Some(entry) = pending_map.get(&corr_id) {
                            let _ = entry.value().send(envelope).await;
                        }
                        if is_end {
                            pending_map.remove(&corr_id);
                        }
                    }
                    Err(status) => {
                        tracing::error!(status = %status, "Control response stream terminated with error");
                        break;
                    }
                }
            }
        });
        Ok(command_tx)
    }

    /// Re-opens the control stream and swaps in the fresh command sender, serialized
    /// by a mutex so concurrent failures trigger only one reconnect.
    ///
    /// # Returns
    /// `Ok(())` once the replacement stream is installed.
    ///
    /// # Errors
    /// Returns an error if reopening the control channel fails; the old sender is left untouched.
    pub async fn reconnect(&self) -> Result<()> {
        let _guard = self.reconnect_lock.lock().await;
        let command_tx = Self::open_control_channel(
            &self.streaming_endpoint,
            &self.auth_header_value,
            &self.pending_requests,
        )
        .await?;
        *self.command_tx.write().await = command_tx;
        Ok(())
    }

    /// Sends one command over the control stream, waits for the terminal response
    /// envelope, and maps its HTTP-style status onto the application error model.
    ///
    /// Retries once after reconnecting if the command channel is closed. Payload
    /// fragments and binary chunks are accumulated across envelopes; the whole
    /// exchange is bounded by a 30-second timeout. Status `200`/`201` yield `Ok`;
    /// `400` → `Validation`, `404` → `NotFound`, `409` → `Conflict`,
    /// `503` → `ServiceUnavailable`, and any other code → `ExternalService`.
    ///
    /// # Arguments
    /// - `command_oneof`: command variant plus its protobuf payload to execute remotely.
    ///
    /// # Returns
    /// The aggregated terminal envelope, including concatenated JSON payload and binary data.
    ///
    /// # Errors
    /// Returns an error when the stream cannot be sent to even after reconnect, the
    /// stream closes without a terminal envelope, the 30-second deadline elapses, or
    /// the remote status code indicates failure.
    async fn send_command(
        &self,
        command_oneof: control_command::Command,
    ) -> Result<ControlDataEnvelope> {
        self.send_command_with_timeout(command_oneof, Duration::from_secs(30))
            .await
    }

    async fn send_command_with_timeout(
        &self,
        command_oneof: control_command::Command,
        timeout: Duration,
    ) -> Result<ControlDataEnvelope> {
        let correlation_id = Uuid::new_v4().to_string();
        let (tx, mut rx) = mpsc::channel::<ControlDataEnvelope>(32);
        self.pending_requests.insert(correlation_id.clone(), tx);

        let cmd = ControlCommand {
            correlation_id: correlation_id.clone(),
            command: Some(command_oneof.clone()),
        };

        let sender = self.command_tx.read().await.clone();
        if sender.send(cmd).await.is_err() {
            if let Err(error) = self.reconnect().await {
                self.pending_requests.remove(&correlation_id);
                return Err(error);
            }
            let cmd = ControlCommand {
                correlation_id: correlation_id.clone(),
                command: Some(command_oneof),
            };
            let sender = self.command_tx.read().await.clone();
            if let Err(e) = sender.send(cmd).await {
                self.pending_requests.remove(&correlation_id);
                return Err(AppError::ExternalService(format!(
                    "Failed to send command to DataControl stream: {e}"
                )));
            }
        }

        let mut accumulated_payload = String::new();
        let mut last_status = 200;
        let mut last_binary = Vec::new();

        let result = tokio::time::timeout(timeout, async {
            while let Some(envelope) = rx.recv().await {
                last_status = envelope.status_code;
                if !envelope.payload_json.is_empty() {
                    accumulated_payload.push_str(&envelope.payload_json);
                }
                if !envelope.binary_chunk.is_empty() {
                    last_binary.extend_from_slice(&envelope.binary_chunk);
                }
                if envelope.is_end_of_stream {
                    return Ok(ControlDataEnvelope {
                        correlation_id: correlation_id.clone(),
                        status_code: last_status,
                        error_message: envelope.error_message,
                        is_end_of_stream: true,
                        payload_json: accumulated_payload,
                        binary_chunk: last_binary,
                    });
                }
            }
            Err(AppError::ExternalService(
                "Control stream closed without terminal envelope".into(),
            ))
        })
        .await;

        self.pending_requests.remove(&correlation_id);

        match result {
            Ok(Ok(envelope)) => {
                if envelope.status_code == 200 || envelope.status_code == 201 {
                    Ok(envelope)
                } else if envelope.status_code == 404 {
                    Err(AppError::NotFound(envelope.error_message))
                } else if envelope.status_code == 400 {
                    Err(AppError::Validation(envelope.error_message))
                } else if envelope.status_code == 409 {
                    Err(AppError::Conflict(envelope.error_message))
                } else if envelope.status_code == 503 {
                    Err(AppError::ServiceUnavailable(envelope.error_message))
                } else {
                    Err(AppError::ExternalService(envelope.error_message))
                }
            }
            Ok(Err(e)) => Err(e),
            Err(_) => Err(AppError::ExternalService(
                "Timed out waiting for DataControl response".into(),
            )),
        }
    }

    /// Executes a command and deserializes the aggregated JSON payload into `T`.
    ///
    /// # Arguments
    /// - `command_oneof`: command to send to the Intelligence service.
    ///
    /// # Returns
    /// The decoded payload matching the expected response contract.
    ///
    /// # Errors
    /// Propagates command failures and returns an error if the payload does not
    /// conform to `T`'s schema (the raw payload is logged for diagnosis).
    async fn execute_json<T: DeserializeOwned>(
        &self,
        command_oneof: control_command::Command,
    ) -> Result<T> {
        self.execute_json_with_timeout(command_oneof, Duration::from_secs(30))
            .await
    }

    async fn execute_json_with_timeout<T: DeserializeOwned>(
        &self,
        command_oneof: control_command::Command,
        timeout: Duration,
    ) -> Result<T> {
        let envelope = self.send_command_with_timeout(command_oneof, timeout).await?;
        serde_json::from_str(&envelope.payload_json).map_err(|e| {
            tracing::error!(error = %e, payload = %envelope.payload_json, "Payload did not match expected contract schema");
            AppError::ExternalService(format!("Intelligence payload did not match contract: {e}"))
        })
    }

    /// Fetches every workflow definition registered with the Intelligence service.
    ///
    /// # Returns
    /// The full list of available workflow definitions.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_workflows(&self) -> Result<Vec<WorkflowDefinition>> {
        self.execute_json(control_command::Command::ListWorkflows(
            ListWorkflowsCommand {},
        ))
        .await
    }

    /// Lists workflow runs filtered by IDs, workspace, status, and run type.
    ///
    /// # Arguments
    /// - `run_ids`: optional explicit set of run IDs to restrict the result to.
    /// - `workspace_id`: optional workspace scope.
    /// - `status`: optional run status filter.
    /// - `run_type`: optional run type filter.
    /// - `limit`: maximum number of runs to return.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    ///
    /// # Returns
    /// One page of runs together with the cursor for the next page.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_runs(
        &self,
        run_ids: Vec<String>,
        workspace_id: Option<String>,
        status: Option<String>,
        run_type: Option<String>,
        limit: u32,
        cursor: Option<String>,
    ) -> Result<RunsPageResponse> {
        self.execute_json(control_command::Command::ListRuns(ListRunsCommand {
            run_ids,
            workspace_id,
            status,
            run_type,
            limit,
            cursor,
        }))
        .await
    }

    /// Looks up a single workflow run by its identifier.
    ///
    /// # Arguments
    /// - `run_id`: identifier of the run to fetch.
    ///
    /// # Returns
    /// The requested workflow run.
    ///
    /// # Errors
    /// Returns `NotFound` when the run does not exist, or another error if the
    /// command fails or the payload is malformed.
    pub async fn get_run(&self, run_id: &str) -> Result<WorkflowRun> {
        self.execute_json(control_command::Command::GetRun(GetRunCommand {
            run_id: run_id.to_string(),
        }))
        .await
    }

    /// Creates a new workflow run from the supplied job/application details.
    ///
    /// # Arguments
    /// - `payload`: creation payload including workspace/user/workflow identity,
    ///   company and role metadata, resume text or upload reference, and optional LLM config.
    /// - `idempotency_key`: optional caller-supplied key that lets the backend deduplicate retries.
    ///
    /// # Returns
    /// The newly created workflow run as reported by the Intelligence service.
    ///
    /// # Errors
    /// Returns an error if the command fails, the payload is invalid, or the response
    /// does not match the run contract.
    pub async fn create_run(
        &self,
        payload: &CreateRunPayload,
        idempotency_key: Option<&str>,
    ) -> Result<WorkflowRun> {
        let llm_config_json = payload
            .llm_config
            .as_ref()
            .map(|v| serde_json::to_string(v).unwrap_or_default());

        self.execute_json(control_command::Command::CreateRun(CreateRunCommand {
            workspace_id: payload.workspace_id.clone(),
            user_id: payload.user_id.clone(),
            workflow_id: payload.workflow_id.clone(),
            company_name: payload.company_name.clone(),
            role_title: payload.role_title.clone(),
            company_urls: payload.company_urls.clone(),
            resume_text: payload.resume_text.clone(),
            resume_upload_id: payload.resume_upload_id.clone(),
            resume_filename: payload.resume_filename.clone(),
            job_description: payload.job_description.clone(),
            jd_url: payload.jd_url.clone(),
            seniority: payload.seniority.clone(),
            user_prompt: payload.user_prompt.clone(),
            workflow_mode: payload.workflow_mode.clone(),
            llm_config_json,
            idempotency_key: idempotency_key.map(str::to_owned),
        }))
        .await
    }

    /// Submits an additional user prompt to resume a run's planning phase.
    ///
    /// # Arguments
    /// - `run_id`: run to resume.
    /// - `payload`: resume request containing the follow-up prompt.
    ///
    /// # Returns
    /// The raw JSON result produced by the resumed plan step.
    ///
    /// # Errors
    /// Returns an error if the run is unknown, the command fails, or the payload is malformed.
    pub async fn resume_plan(
        &self,
        run_id: &str,
        payload: &ResumePlanPayload,
    ) -> Result<serde_json::Value> {
        let llm_config_json = payload
            .llm_config
            .as_ref()
            .and_then(|config| serde_json::to_string(config).ok());
        self.execute_json(control_command::Command::ResumePlan(ResumePlanCommand {
            run_id: run_id.to_string(),
            prompt: payload.prompt.clone(),
            llm_config_json,
        }))
        .await
    }

    /// Requests cancellation of a workflow run.
    ///
    /// # Arguments
    /// - `run_id`: identifier of the run to cancel.
    ///
    /// # Returns
    /// The run in its post-cancellation state.
    ///
    /// # Errors
    /// Returns `NotFound` for an unknown run, or another error if the command
    /// fails or the response is malformed.
    pub async fn cancel_run(&self, run_id: &str) -> Result<WorkflowRun> {
        self.execute_json(control_command::Command::CancelRun(CancelRunCommand {
            run_id: run_id.to_string(),
        }))
        .await
    }

    /// Requests permanent deletion of a workflow run and its associated records.
    pub async fn delete_run(&self, run_id: &str) -> Result<serde_json::Value> {
        self.execute_json(control_command::Command::DeleteRun(DeleteRunCommand {
            run_id: run_id.to_string(),
        }))
        .await
    }

    /// Requests on-demand deep-dive expansion for a single learning unit.
    pub async fn deepen_learning_unit(
        &self,
        workspace_id: &str,
        lesson_id: &str,
        llm_config_json: Option<String>,
    ) -> Result<serde_json::Value> {
        self.execute_json_with_timeout(
            control_command::Command::DeepenLearningUnit(
                DeepenLearningUnitCommand {
                    workspace_id: workspace_id.to_string(),
                    lesson_id: lesson_id.to_string(),
                    llm_config_json,
                },
            ),
            Duration::from_secs(120),
        )
        .await
    }

    /// Lists configured LLM providers for Tutor/Study Chat via the standalone Tutor gRPC service.
    pub async fn tutor_list_providers(
        &self,
        llm_config_json: Option<String>,
    ) -> Result<serde_json::Value> {
        let endpoint = std::env::var("TUTOR_GRPC_ENDPOINT")
            .unwrap_or_else(|_| "http://127.0.0.1:50053".to_string());
        let channel = Endpoint::from_shared(endpoint)
            .map_err(|e| AppError::Internal(format!("Invalid tutor endpoint: {e}")))?
            .connect_timeout(Duration::from_secs(5))
            .timeout(Duration::from_secs(15))
            .connect()
            .await
            .map_err(|e| AppError::Internal(format!("Failed to connect to tutor service: {e}")))?;
        let mut client = proto::tutor::tutor_service_client::TutorServiceClient::new(channel);
        let mut request = tonic::Request::new(proto::tutor::ListProvidersRequest {
            llm_config_json: llm_config_json.unwrap_or_default(),
        });
        request
            .metadata_mut()
            .insert("authorization", self.auth_header_value.clone());
        let resp = client
            .list_providers(request)
            .await
            .map_err(|e| AppError::Internal(format!("Tutor ListProviders failed: {e}")))?
            .into_inner();
        let providers: Vec<serde_json::Value> = resp
            .providers
            .into_iter()
            .map(|p| {
                serde_json::json!({
                    "provider_key": p.provider_key,
                    "name": p.name,
                    "has_key": p.has_key,
                    "base_url": p.base_url,
                    "default_models": p.default_models,
                    "default_model": p.default_model,
                })
            })
            .collect();
        Ok(serde_json::json!({ "providers": providers }))
    }

    /// Lists live models for one provider via the standalone Tutor gRPC service.
    pub async fn tutor_list_provider_models(
        &self,
        provider_key: &str,
        llm_config_json: Option<String>,
    ) -> Result<serde_json::Value> {
        let endpoint = std::env::var("TUTOR_GRPC_ENDPOINT")
            .unwrap_or_else(|_| "http://127.0.0.1:50053".to_string());
        let channel = Endpoint::from_shared(endpoint)
            .map_err(|e| AppError::Internal(format!("Invalid tutor endpoint: {e}")))?
            .connect_timeout(Duration::from_secs(5))
            .timeout(Duration::from_secs(15))
            .connect()
            .await
            .map_err(|e| AppError::Internal(format!("Failed to connect to tutor service: {e}")))?;
        let mut client = proto::tutor::tutor_service_client::TutorServiceClient::new(channel);
        let mut request = tonic::Request::new(proto::tutor::ListProviderModelsRequest {
            provider_key: provider_key.to_string(),
            llm_config_json: llm_config_json.unwrap_or_default(),
        });
        request
            .metadata_mut()
            .insert("authorization", self.auth_header_value.clone());
        let resp = client
            .list_provider_models(request)
            .await
            .map_err(|e| AppError::Internal(format!("Tutor ListProviderModels failed: {e}")))?
            .into_inner();
        let models: Vec<serde_json::Value> = resp
            .models
            .into_iter()
            .map(|m| {
                serde_json::json!({
                    "id": m.id,
                    "name": m.name,
                    "owned_by": m.owned_by,
                })
            })
            .collect();
        Ok(serde_json::json!({
            "provider_key": resp.provider_key,
            "models": models,
            "source": resp.source,
        }))
    }

    /// Sends a workspace tutor/study-agent chat turn over gRPC to `server/tutor`.
    #[allow(clippy::too_many_arguments)]
    pub async fn tutor_workspace_chat(
        &self,
        workspace_id: &str,
        message: &str,
        history_json: &str,
        lesson_id: Option<String>,
        session_title: Option<String>,
        section_context: Option<String>,
        llm_config_json: Option<String>,
        provider_key: Option<String>,
        model: Option<String>,
        mode: Option<String>,
    ) -> Result<serde_json::Value> {
        let endpoint = std::env::var("TUTOR_GRPC_ENDPOINT")
            .unwrap_or_else(|_| "http://127.0.0.1:50053".to_string());
        let channel = Endpoint::from_shared(endpoint)
            .map_err(|e| AppError::Internal(format!("Invalid tutor endpoint: {e}")))?
            .connect_timeout(Duration::from_secs(5))
            .timeout(Duration::from_secs(90))
            .connect()
            .await
            .map_err(|e| AppError::Internal(format!("Failed to connect to tutor service: {e}")))?;
        let mut client = proto::tutor::tutor_service_client::TutorServiceClient::new(channel);
        let mut request = tonic::Request::new(proto::tutor::TutorWorkspaceChatRequest {
            workspace_id: workspace_id.to_string(),
            message: message.to_string(),
            history_json: history_json.to_string(),
            lesson_id: lesson_id.unwrap_or_default(),
            session_title: session_title.unwrap_or_default(),
            section_context: section_context.unwrap_or_default(),
            llm_config_json: llm_config_json.unwrap_or_default(),
            provider_key: provider_key.unwrap_or_default(),
            model: model.unwrap_or_default(),
            mode: mode.unwrap_or_else(|| "lesson_tutor".to_string()),
        });
        request
            .metadata_mut()
            .insert("authorization", self.auth_header_value.clone());
        let resp = client
            .workspace_chat(request)
            .await
            .map_err(|e| AppError::Internal(format!("Tutor WorkspaceChat failed: {e}")))?
            .into_inner();
        let citations: Vec<serde_json::Value> = resp
            .citations
            .into_iter()
            .map(|c| {
                serde_json::json!({
                    "id": c.id,
                    "title": c.title,
                    "snippet": c.snippet,
                })
            })
            .collect();
        let videos: Vec<serde_json::Value> = resp
            .videos
            .into_iter()
            .map(|v| {
                serde_json::json!({
                    "video_id": v.video_id,
                    "title": v.title,
                    "url": v.url,
                    "channel": v.channel,
                    "duration": v.duration,
                })
            })
            .collect();
        Ok(serde_json::json!({
            "reply": resp.reply,
            "citations": citations,
            "videos": videos,
            "tool_events": resp.tool_events,
            "provider_used": resp.provider_used,
            "model_used": resp.model_used,
        }))
    }

    /// Sends a RAG-grounded tutor chat message for a workspace or specific lesson.
    #[allow(clippy::too_many_arguments)]
    pub async fn workspace_chat(
        &self,
        workspace_id: &str,
        message: &str,
        history_json: &str,
        lesson_id: Option<String>,
        session_title: Option<String>,
        section_context: Option<String>,
        llm_config_json: Option<String>,
    ) -> Result<serde_json::Value> {
        self.execute_json_with_timeout(
            control_command::Command::WorkspaceChat(
                WorkspaceChatCommand {
                    workspace_id: workspace_id.to_string(),
                    message: message.to_string(),
                    history_json: history_json.to_string(),
                    lesson_id,
                    session_title,
                    section_context,
                    llm_config_json,
                },
            ),
            Duration::from_secs(75),
        )
        .await
    }

    /// Fetches a single task belonging to a workflow run.
    ///
    /// # Arguments
    /// - `run_id`: run that owns the task.
    /// - `task_id`: identifier of the task within that run.
    ///
    /// # Returns
    /// The requested workflow task.
    ///
    /// # Errors
    /// Returns `NotFound` if the run or task does not exist, or another error if
    /// the command fails or the response is malformed.
    pub async fn get_task(&self, run_id: &str, task_id: &str) -> Result<WorkflowTask> {
        self.execute_json(control_command::Command::GetTask(GetTaskCommand {
            run_id: run_id.to_string(),
            task_id: task_id.to_string(),
        }))
        .await
    }

    /// Lists agent executions for a run, newest page first.
    ///
    /// # Arguments
    /// - `run_id`: run whose agent executions are listed.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    /// - `limit`: maximum number of executions to return.
    ///
    /// # Returns
    /// One page of agent executions and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_agents(
        &self,
        run_id: &str,
        cursor: Option<String>,
        limit: u32,
    ) -> Result<AgentExecutionsPageResponse> {
        self.execute_json(control_command::Command::ListAgents(ListAgentsCommand {
            run_id: run_id.to_string(),
            cursor,
            limit,
        }))
        .await
    }

    /// Fetches one agent execution within a run.
    ///
    /// # Arguments
    /// - `run_id`: run that owns the execution.
    /// - `execution_id`: identifier of the agent execution.
    ///
    /// # Returns
    /// The requested agent execution.
    ///
    /// # Errors
    /// Returns `NotFound` if the run or execution does not exist, or another error
    /// if the command fails or the response is malformed.
    pub async fn get_agent(&self, run_id: &str, execution_id: &str) -> Result<AgentExecution> {
        self.execute_json(control_command::Command::GetAgent(GetAgentCommand {
            run_id: run_id.to_string(),
            execution_id: execution_id.to_string(),
        }))
        .await
    }

    /// Lists tool invocations made by one agent execution.
    ///
    /// # Arguments
    /// - `run_id`: run that owns the execution.
    /// - `execution_id`: agent execution whose tool calls are listed.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    /// - `limit`: maximum number of invocations to return.
    ///
    /// # Returns
    /// One page of tool invocations and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_agent_tools(
        &self,
        run_id: &str,
        execution_id: &str,
        cursor: Option<String>,
        limit: u32,
    ) -> Result<ToolInvocationsPageResponse> {
        self.execute_json(control_command::Command::ListAgentTools(
            ListAgentToolsCommand {
                run_id: run_id.to_string(),
                execution_id: execution_id.to_string(),
                cursor,
                limit,
            },
        ))
        .await
    }

    /// Reads a window of captured output for a tool invocation.
    ///
    /// # Arguments
    /// - `run_id`: run that owns the invocation.
    /// - `tool_invocation_id`: invocation whose output is read.
    /// - `offset`: byte or character offset into the stored output.
    /// - `limit`: maximum amount of output to return.
    ///
    /// # Returns
    /// The requested output slice along with its pagination metadata.
    ///
    /// # Errors
    /// Returns an error if the invocation is unknown, the command fails, or the
    /// response payload is malformed.
    pub async fn get_tool_output(
        &self,
        run_id: &str,
        tool_invocation_id: &str,
        offset: u32,
        limit: u32,
    ) -> Result<ToolOutputResponse> {
        self.execute_json(control_command::Command::GetToolOutput(
            GetToolOutputCommand {
                run_id: run_id.to_string(),
                tool_invocation_id: tool_invocation_id.to_string(),
                offset,
                limit,
            },
        ))
        .await
    }

    /// Lists task delegations (hand-offs between agents) for a run.
    ///
    /// # Arguments
    /// - `run_id`: run whose delegations are listed.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    /// - `limit`: maximum number of delegations to return.
    ///
    /// # Returns
    /// One page of delegations and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_delegations(
        &self,
        run_id: &str,
        cursor: Option<String>,
        limit: u32,
    ) -> Result<DelegationsPageResponse> {
        self.execute_json(control_command::Command::ListDelegations(
            ListDelegationsCommand {
                run_id: run_id.to_string(),
                cursor,
                limit,
            },
        ))
        .await
    }

    /// Lists artifacts produced by a run.
    ///
    /// # Arguments
    /// - `run_id`: run whose artifacts are listed.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    /// - `limit`: maximum number of artifacts to return.
    ///
    /// # Returns
    /// One page of artifacts and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn list_artifacts(
        &self,
        run_id: &str,
        cursor: Option<String>,
        limit: u32,
    ) -> Result<ArtifactsPageResponse> {
        self.execute_json(control_command::Command::ListArtifacts(
            ListArtifactsCommand {
                run_id: run_id.to_string(),
                cursor,
                limit,
            },
        ))
        .await
    }

    /// Retrieves a filtered page of run logs.
    ///
    /// # Arguments
    /// - `run_id`: run whose logs are read.
    /// - `cursor`: opaque pagination cursor from a previous page, if any.
    /// - `limit`: maximum number of log entries to return.
    /// - `severity`: optional minimum/exact severity filter.
    /// - `task_id`: optional filter to a single task.
    /// - `execution_id`: optional filter to a single agent execution.
    ///
    /// # Returns
    /// One page of log entries and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn get_logs(
        &self,
        run_id: &str,
        cursor: Option<String>,
        limit: u32,
        severity: Option<String>,
        task_id: Option<String>,
        execution_id: Option<String>,
    ) -> Result<LogsPageResponse> {
        self.execute_json(control_command::Command::GetLogs(GetLogsCommand {
            run_id: run_id.to_string(),
            cursor,
            limit,
            severity,
            task_id,
            execution_id,
        }))
        .await
    }

    /// Fetches the task dependency graph for a run.
    ///
    /// # Arguments
    /// - `run_id`: run whose task graph is requested.
    ///
    /// # Returns
    /// Nodes and edges describing task dependencies.
    ///
    /// # Errors
    /// Returns an error if the run is unknown, the command fails, or the payload is malformed.
    pub async fn get_task_graph(&self, run_id: &str) -> Result<TaskGraphResponse> {
        self.execute_json(control_command::Command::GetTaskGraph(
            GetTaskGraphCommand {
                run_id: run_id.to_string(),
            },
        ))
        .await
    }

    /// Fetches the agent delegation graph for a run.
    ///
    /// # Arguments
    /// - `run_id`: run whose delegation graph is requested.
    ///
    /// # Returns
    /// Nodes and edges describing which agents delegated work to which others.
    ///
    /// # Errors
    /// Returns an error if the run is unknown, the command fails, or the payload is malformed.
    pub async fn get_delegation_graph(&self, run_id: &str) -> Result<DelegationGraphResponse> {
        self.execute_json(control_command::Command::GetDelegationGraph(
            GetDelegationGraphCommand {
                run_id: run_id.to_string(),
            },
        ))
        .await
    }

    /// Replays persisted run events after a sequence number, for SSE catch-up.
    ///
    /// # Arguments
    /// - `run_id`: run whose event history is read.
    /// - `after_seq`: exclusive lower bound; only events with a greater sequence are returned.
    /// - `limit`: maximum number of events to return.
    ///
    /// # Returns
    /// One page of historical events and the next-page cursor.
    ///
    /// # Errors
    /// Returns an error if the command fails or the response payload is malformed.
    pub async fn get_events_history(
        &self,
        run_id: &str,
        after_seq: i64,
        limit: u32,
    ) -> Result<EventsHistoryPageResponse> {
        self.execute_json(control_command::Command::GetEventsHistory(
            GetEventsHistoryCommand {
                run_id: run_id.to_string(),
                after_seq,
                limit,
            },
        ))
        .await
    }

    /// Opens a live workflow-event stream and adapts it into Server-Sent Events.
    ///
    /// Subscribes after `after_seq`, then forwards each frame as an SSE event whose
    /// ID is the frame sequence, whose event name is the frame type, and whose data
    /// is the raw JSON payload. The stream terminates at the first terminal frame or
    /// on a transport error, both treated as a clean end of stream.
    ///
    /// # Arguments
    /// - `run_id`: run to subscribe to.
    /// - `after_seq`: resume point; events at or before this sequence are skipped by the backend.
    ///
    /// # Returns
    /// A stream of SSE events that never yields an error item.
    ///
    /// # Errors
    /// Returns an error if the streaming endpoint cannot be connected or the
    /// subscription RPC cannot be established.
    pub async fn stream_run_events(
        &self,
        run_id: String,
        after_seq: u64,
    ) -> Result<impl Stream<Item = std::result::Result<Event, std::convert::Infallible>>> {
        let channel = self.streaming_endpoint.connect().await.map_err(|e| {
            AppError::ExternalService(format!("Failed to connect for streaming: {e}"))
        })?;

        let mut stream_client =
            proto::streaming::workflow_event_stream_service_client::WorkflowEventStreamServiceClient::with_interceptor(
                channel,
                {
                    let auth_val = self.auth_header_value.clone();
                    move |mut req: tonic::Request<()>| {
                        req.metadata_mut().insert("authorization", auth_val.clone());
                        Ok(req)
                    }
                },
            );

        let (sub_tx, sub_rx) = mpsc::channel::<EventStreamClientMessage>(16);

        let sub_msg = EventStreamClientMessage {
            message: Some(event_stream_client_message::Message::Subscribe(
                SubscribeRunMessage { run_id, after_seq },
            )),
        };
        let _ = sub_tx.send(sub_msg).await;

        let request_stream = ReceiverStream::new(sub_rx);
        let incoming_stream = stream_client
            .stream_workflow_events(tonic::Request::new(request_stream))
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("Failed to open WorkflowEventStream: {e}"))
            })?
            .into_inner();

        let sse_stream = async_stream::stream! {
            let mut stream = incoming_stream;
            let _keepalive_tx = sub_tx;
            while let Some(item) = stream.next().await {
                match item {
                    Ok(frame) => {
                        let is_term = frame.is_terminal;
                        let event = Event::default()
                            .id(frame.seq.to_string())
                            .event(frame.event_type)
                            .data(frame.payload_json);
                        yield Ok(event);
                        if is_term {
                            break;
                        }
                    }
                    Err(e) => {
                        tracing::debug!(error = %e, "gRPC EventStream ended with error");
                        break;
                    }
                }
            }
        };

        Ok(sse_stream)
    }
}
