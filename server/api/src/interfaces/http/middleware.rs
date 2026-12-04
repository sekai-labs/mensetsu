use axum::{
    body::Body,
    http::{Request, Response},
    middleware::Next,
};
use tracing::{info_span, Instrument};
use uuid::Uuid;

/// Propagates or generates a correlation id and instruments the inner request with it.
///
/// Reuses the incoming `x-correlation-id` header when present, otherwise generates a UUID. The id
/// is attached to a tracing span around the downstream handler and echoed back in the response
/// header, giving logs and clients a shared request identifier.
///
/// # Arguments
/// * `req` - Incoming request whose headers may carry a correlation id.
/// * `next` - Remaining middleware/handler chain to run inside the tracing span.
///
/// # Returns
/// The downstream response with the resolved `x-correlation-id` header set when it parses as a
/// valid header value.
pub async fn correlation_id_middleware(req: Request<Body>, next: Next) -> Response<Body> {
    let correlation_id = req
        .headers()
        .get("x-correlation-id")
        .and_then(|h| h.to_str().ok())
        .map(String::from)
        .unwrap_or_else(|| Uuid::new_v4().to_string());

    let span = info_span!("request", correlation_id = %correlation_id);
    let mut res = next.run(req).instrument(span).await;
    if let Ok(val) = correlation_id.parse() {
        res.headers_mut().insert("x-correlation-id", val);
    }
    res
}
