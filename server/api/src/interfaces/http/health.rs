use axum::{http::StatusCode, response::IntoResponse, Json};
use serde_json::json;

/// Liveness probe used by orchestrators to confirm the HTTP process is running.
///
/// # Returns
/// Always responds `200 OK` with a JSON body of `{"status":"healthy"}`; no dependencies are
/// checked, so it should only be used for liveness.
pub async fn health_check() -> impl IntoResponse {
    (StatusCode::OK, Json(json!({ "status": "healthy" })))
}

/// Readiness probe indicating the service finished startup and can accept traffic.
///
/// # Returns
/// Always responds `200 OK` with a JSON body of `{"status":"ready"}`; it performs no downstream
/// dependency checks.
pub async fn ready_check() -> impl IntoResponse {
    (StatusCode::OK, Json(json!({ "status": "ready" })))
}
