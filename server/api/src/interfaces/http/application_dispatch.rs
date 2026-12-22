use chrono::Utc;
use serde::Deserialize;
use uuid::Uuid;

use crate::{
    contexts::identity::domain::UserId,
    interfaces::{
        grpc::CreateRunPayload,
        http::{
            applications::clean_id,
            workspaces::{resolve_llm_config, AppState},
        },
    },
    shared::{error::AppError, Result},
};

const DISPATCH_BATCH_SIZE: i64 = 20;
const DISPATCH_LEASE_SECONDS: i64 = 90;
const DISPATCH_MAX_BACKOFF_SECONDS: i64 = 300;

#[derive(Debug, Clone, Deserialize)]
struct DispatchRow {
    id: String,
    workspace_id: String,
    user_id: String,
    application_id: String,
    attempts: i64,
}

struct ClaimedDispatch {
    row: DispatchRow,
    token: String,
}

#[derive(Debug, Deserialize)]
struct DispatchApplicationRow {
    company_name: String,
    role_title: String,
    job_description: String,
    source_url: String,
    resume_upload_id: String,
    resume_filename: Option<String>,
    status: String,
}

/// Processes one batch of due application-dispatch rows across all workspaces.
///
/// # Arguments
/// * `state` - Application state providing the database, gRPC client, and LLM config resolution.
///
/// # Returns
/// The number of dispatches successfully delivered to the intelligence service.
///
/// # Errors
/// Returns a database error while loading rows or a delivery/recording error that prevents further
/// processing of the batch.
pub async fn drain_once(state: &AppState) -> Result<usize> {
    drain_dispatch_batch(state, None).await
}

/// Processes one batch of due application-dispatch rows limited to a single workspace.
///
/// # Arguments
/// * `state` - Application state providing the database, gRPC client, and LLM config resolution.
/// * `workspace_id` - Workspace whose pending dispatches should be drained.
///
/// # Returns
/// The number of dispatches successfully delivered for that workspace.
///
/// # Errors
/// Returns a database error or a delivery/recording failure encountered while draining.
pub async fn drain_once_for_workspace(state: &AppState, workspace_id: &str) -> Result<usize> {
    drain_dispatch_batch(state, Some(workspace_id)).await
}

/// Loads up to [`DISPATCH_BATCH_SIZE`] due or expired-lease dispatches, claims each one, and
/// attempts delivery, recording failures for later retry.
///
/// # Arguments
/// * `state` - Application state used for database access and delivery.
/// * `workspace_id` - Optional workspace filter; `None` drains all workspaces.
///
/// # Returns
/// The count of rows whose delivery completed and was acknowledged.
///
/// # Errors
/// Returns a database error for unreadable/malformed rows and propagates failures from claiming or
/// recording failed dispatches.
async fn drain_dispatch_batch(state: &AppState, workspace_id: Option<&str>) -> Result<usize> {
    let query = if workspace_id.is_some() {
        "SELECT id, workspace_id, user_id, application_id, attempts, due_at FROM application_dispatch WHERE workspace_id=type::record('workspace',$workspace_id) AND ((state='pending' AND due_at<=time::now()) OR (state='leased' AND lease_until<=time::now())) ORDER BY due_at ASC LIMIT $limit;"
    } else {
        "SELECT id, workspace_id, user_id, application_id, attempts, due_at FROM application_dispatch WHERE (state='pending' AND due_at<=time::now()) OR (state='leased' AND lease_until<=time::now()) ORDER BY due_at ASC LIMIT $limit;"
    };
    let mut request = state
        .db
        .client
        .query(query)
        .bind(("limit", DISPATCH_BATCH_SIZE));
    if let Some(workspace_id) = workspace_id {
        request = request.bind(("workspace_id", clean_id(workspace_id)));
    }
    let mut result = request
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let values: Vec<serde_json::Value> = result
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows = values
        .into_iter()
        .map(serde_json::from_value)
        .collect::<std::result::Result<Vec<DispatchRow>, _>>()
        .map_err(|e| AppError::Database(format!("Malformed application dispatch: {e}")))?;
    let mut delivered = 0;
    for row in rows {
        let Some(claim) = claim_dispatch(state, row).await? else {
            continue;
        };
        match deliver_claim(state, &claim).await {
            Ok(true) => delivered += 1,
            Ok(false) => {}
            Err(error) => {
                tracing::warn!(
                    dispatch_id = %clean_id(&claim.row.id),
                    error = %error,
                    "Application dispatch delivery failed"
                );
                record_failure(state, &claim, &error).await?;
            }
        }
    }
    Ok(delivered)
}

/// Starts a background task that drains dispatch work every five seconds for the process lifetime.
///
/// Errors are logged rather than propagated, so transient database or intelligence outages do not
/// stop the worker. Missed ticks are delayed instead of coalesced to avoid request bursts.
///
/// # Arguments
/// * `state` - Application state owned by the spawned task.
pub fn spawn_dispatcher(state: AppState) {
    tokio::spawn(async move {
        let mut ticker = tokio::time::interval(std::time::Duration::from_secs(5));
        ticker.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);
        loop {
            ticker.tick().await;
            match drain_once(&state).await {
                Ok(0) => {}
                Ok(delivered) => {
                    tracing::info!(
                        delivered = delivered,
                        "Application dispatch delivered pending work"
                    );
                }
                Err(error) => {
                    tracing::warn!(error = %error, "Application dispatch drain failed");
                }
            }
        }
    });
}

/// Atomically leases a due dispatch row for this worker, preventing concurrent delivery.
///
/// Writes a fresh lease token and expiry ([`DISPATCH_LEASE_SECONDS`] ahead) only while the row is
/// still pending and due or has an expired lease.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `row` - Dispatch row previously read as due.
///
/// # Returns
/// `Some(claim)` when the lease was acquired, or `None` when another worker won the row.
///
/// # Errors
/// Returns a database error when the lease update fails.
async fn claim_dispatch(state: &AppState, row: DispatchRow) -> Result<Option<ClaimedDispatch>> {
    let token = Uuid::new_v4().to_string();
    let lease_until = Utc::now() + chrono::Duration::seconds(DISPATCH_LEASE_SECONDS);
    let mut result = state
        .db
        .client
        .query(
            "UPDATE type::record('application_dispatch',$id) SET state='leased', lease_until=$lease_until, lease_token=$lease_token, updated_at=time::now() WHERE (state='pending' AND due_at<=time::now()) OR (state='leased' AND lease_until<=time::now()) RETURN AFTER;",
        )
        .bind(("id", clean_id(&row.id)))
        .bind(("lease_until", lease_until))
        .bind(("lease_token", token.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let claimed: Vec<serde_json::Value> = result
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    if claimed.is_empty() {
        return Ok(None);
    }
    Ok(Some(ClaimedDispatch { row, token }))
}

/// Builds the intelligence workflow payload for a leased dispatch, submits it, and acknowledges
/// delivery.
///
/// Only applications in the `submitted` state are dispatched; the created run uses the
/// `interview-preparation-hybrid` workflow with the applicant's resolved LLM configuration.
///
/// # Arguments
/// * `state` - Application state providing the database, gRPC client, and LLM resolution.
/// * `claim` - Leased dispatch being delivered.
///
/// # Returns
/// `true` when the run was created and the dispatch marked delivered, or `false` when the lease
/// was lost before acknowledgement.
///
/// # Errors
/// Returns `Conflict` for a missing or non-submitted application, and database/gRPC errors for
/// lookup, config resolution, or run creation failures.
async fn deliver_claim(state: &AppState, claim: &ClaimedDispatch) -> Result<bool> {
    let app_id = clean_id(&claim.row.application_id);
    let uid = clean_id(&claim.row.user_id);
    let workspace_id = clean_id(&claim.row.workspace_id);
    let mut result = state
        .db
        .client
        .query(
            "SELECT company_name, role_title, job_description, source_url, resume_upload_id, resume_upload_id.filename AS resume_filename, status FROM type::record('job_application',$app_id) WHERE user_id=type::record('user',$uid) LIMIT 1;",
        )
        .bind(("app_id", app_id))
        .bind(("uid", uid.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let values: Vec<serde_json::Value> = result
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    let application: DispatchApplicationRow = values
        .into_iter()
        .next()
        .ok_or_else(|| AppError::Conflict("Dispatch application not found".into()))
        .and_then(|value| {
            serde_json::from_value(value)
                .map_err(|e| AppError::Database(format!("Malformed dispatch application: {e}")))
        })?;
    if application.status != "submitted" {
        return Err(AppError::Conflict(
            "Dispatch application is not submitted".into(),
        ));
    }
    let payload = CreateRunPayload {
        workspace_id: workspace_id.clone(),
        user_id: uid.clone(),
        workflow_id: "interview-preparation-hybrid".into(),
        company_name: application.company_name,
        role_title: application.role_title,
        company_urls: vec![application.source_url.clone()],
        resume_text: String::new(),
        resume_upload_id: Some(clean_id(&application.resume_upload_id)),
        resume_filename: application.resume_filename,
        job_description: application.job_description,
        jd_url: Some(application.source_url),
        seniority: None,
        user_prompt: None,
        workflow_mode: Some("hybrid".into()),
        llm_config: resolve_llm_config(state, &UserId(uid)).await?,
    };
    let run = state
        .grpc_client
        .create_run(&payload, Some(workspace_id.as_str()))
        .await?;
    mark_delivered(state, claim, &run.id).await
}

/// Marks a leased dispatch as delivered, recording the created run id and clearing lease fields.
///
/// The update is conditional on the lease token so a worker whose lease expired cannot overwrite
/// another worker's claim.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `claim` - Lease that is being acknowledged.
/// * `run_id` - Id of the intelligence run created for this dispatch.
///
/// # Returns
/// `true` when the row was updated, `false` when the lease was no longer held (logged as a warning).
///
/// # Errors
/// Returns a database error when the update query fails.
async fn mark_delivered(state: &AppState, claim: &ClaimedDispatch, run_id: &str) -> Result<bool> {
    let mut result = state
        .db
        .client
        .query(
            "UPDATE type::record('application_dispatch',$id) SET state='delivered', run_id=$run_id, lease_until=NONE, lease_token=NONE, last_error=NONE, updated_at=time::now() WHERE state='leased' AND lease_token=$lease_token RETURN AFTER;",
        )
        .bind(("id", clean_id(&claim.row.id)))
        .bind(("run_id", run_id.to_string()))
        .bind(("lease_token", claim.token.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = result
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    if rows.is_empty() {
        tracing::warn!(
            dispatch_id = %clean_id(&claim.row.id),
            "Application dispatch lease was lost before delivery acknowledgement"
        );
        return Ok(false);
    }
    Ok(true)
}

/// Returns a failed dispatch to the pending queue with exponential backoff and a truncated error.
///
/// The attempt count is incremented, the delay is `5 * 2^attempts` seconds capped at
/// [`DISPATCH_MAX_BACKOFF_SECONDS`] (300 s), and the last error is limited to 1024 characters. The
/// update only applies while the lease token still matches; a lost lease is logged and ignored.
///
/// # Arguments
/// * `state` - Application state providing the database client.
/// * `claim` - Lease that failed delivery.
/// * `error` - Failure to persist for operator visibility and later diagnosis.
///
/// # Returns
/// `Ok(())` once the retry has been scheduled or the lost lease has been detected.
///
/// # Errors
/// Returns a database error when the rescheduling update fails.
async fn record_failure(state: &AppState, claim: &ClaimedDispatch, error: &AppError) -> Result<()> {
    let attempts = claim.row.attempts.saturating_add(1);
    let exponent = attempts.clamp(0, 6) as u32;
    let backoff = (5_i64 * 2_i64.pow(exponent)).min(DISPATCH_MAX_BACKOFF_SECONDS);
    let due_at = Utc::now() + chrono::Duration::seconds(backoff);
    let last_error: String = error.to_string().chars().take(1024).collect();
    let mut result = state
        .db
        .client
        .query(
            "UPDATE type::record('application_dispatch',$id) SET state='pending', attempts=$attempts, due_at=$due_at, lease_until=NONE, lease_token=NONE, last_error=$last_error, updated_at=time::now() WHERE state='leased' AND lease_token=$lease_token RETURN AFTER;",
        )
        .bind(("id", clean_id(&claim.row.id)))
        .bind(("attempts", attempts))
        .bind(("due_at", due_at))
        .bind(("last_error", last_error))
        .bind(("lease_token", claim.token.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = result
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    if rows.is_empty() {
        tracing::warn!(
            dispatch_id = %clean_id(&claim.row.id),
            "Application dispatch lease was lost before retry scheduling"
        );
    }
    Ok(())
}
