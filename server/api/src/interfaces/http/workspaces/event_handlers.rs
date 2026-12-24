use axum::{
    extract::{Path, State},
    response::sse::{Event, KeepAlive, Sse},
};
use std::convert::Infallible;
use std::time::Duration;
use tokio::time::sleep;
use tokio_stream::Stream;

use super::auth_check::verify_workspace_owner;
use super::AppState;
use crate::interfaces::http::extractors::authenticated_user::AuthenticatedUser;
use crate::shared::error::AppError;

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/events",
    responses((status = 200, description = "Server-sent workspace progress events"), (status = 403))
)]
/// Streams workspace phase/progress changes to the client as server-sent events.
///
/// Authorizes ownership first, then polls the workspace row every 500 ms and emits a `progress`
/// event whenever the phase or percentage changes. The stream ends after a `ready` or `failed`
/// phase and sends keep-alive pings every 15 seconds while open.
///
/// # Arguments
/// * `state` - Application state containing the SurrealDB client.
/// * `auth_user` - Authenticated caller, used for the ownership check.
/// * `id` - Workspace id from the path, optionally `workspace:`-prefixed.
///
/// # Returns
/// An SSE response carrying progress events for the workspace.
///
/// # Errors
/// Returns the error from the ownership check when the caller may not read this workspace.
pub async fn workspace_events(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Sse<impl Stream<Item = std::result::Result<Event, Infallible>>>, AppError>
{
    let clean_id = id.replace("workspace:", "").replace('`', "");
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;

    let db = state.db.client.clone();
    let stream = async_stream::stream! {
        let mut last_phase = String::new();
        let mut last_progress = 0u8;

        loop {
            let result = db
                .query("SELECT * FROM type::record('workspace', $id);")
                .bind(("id", clean_id.clone()))
                .await;

            if let Ok(mut res) = result {
                let item: Option<serde_json::Value> = res.take(0).unwrap_or(None);
                if let Some(w) = item {
                    let current_phase = w["current_phase"].as_str().unwrap_or("preparing_input").to_string();
                    let progress_percent = w["progress_percent"].as_u64().unwrap_or(0) as u8;
                    let ws_status = w["status"].as_str().unwrap_or("pending").to_string();

                    if current_phase != last_phase || progress_percent != last_progress {
                        last_phase = current_phase.clone();
                        last_progress = progress_percent;

                        let payload = serde_json::json!({
                            "workspace_id": clean_id,
                            "phase": current_phase,
                            "status": ws_status,
                            "progress_percent": progress_percent,
                            "message": format!("Progress update: {current_phase} ({progress_percent}%)")
                        });

                        yield Ok(Event::default().event("progress").data(payload.to_string()));

                        if current_phase == "ready"
                            || current_phase == "completed"
                            || current_phase == "failed"
                            || ws_status == "ready"
                            || ws_status == "failed"
                        {
                            break;
                        }
                    }
                }
            }

            sleep(Duration::from_millis(500)).await;
        }
    };

    Ok(Sse::new(stream).keep_alive(KeepAlive::new().interval(Duration::from_secs(15))))
}
