//! What every request goes through: the request id and access log, security headers, CORS and panic recovery.

use std::any::Any;
use std::time::{Duration, Instant};

use axum::extract::{Request, State};
use axum::http::{HeaderName, HeaderValue, Method, StatusCode, header};
use axum::middleware::Next;
use axum::response::{IntoResponse, Response};
use tower_http::cors::{AllowOrigin, CorsLayer};
use tracing::Instrument;

use crate::problem::Problem;

/// Carries the request id in and out.
pub static REQUEST_ID: HeaderName = HeaderName::from_static("x-request-id");

/// The request being handled: read by [`Problem`] for its `instance` and `request_id`.
#[derive(Clone, Debug)]
pub struct RequestInfo {
    /// The request id.
    pub id: String,
    /// The path, without the query string (which may hold personal data).
    pub path: String,
}

tokio::task_local! {
    static REQUEST: RequestInfo;
}

/// The request being handled, if any.
pub fn current() -> Option<RequestInfo> {
    REQUEST.try_with(Clone::clone).ok()
}

/// What an incoming request id may be: 1 to 255 letters, digits, `_`, `-` or `@` (Rails' rule).
fn valid_id(id: &str) -> bool {
    (1..=255).contains(&id.len())
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_-@".contains(&b))
}

/// Keeps a valid incoming `X-Request-ID`, else makes one (a UUID); runs the request in a `request` span that
/// carries it (so every log line has it) and sends it back. Then writes one access log line: method, path,
/// status and duration. The probes log at debug level, so they do not fill the logs.
pub async fn request_id(request: Request, next: Next) -> Response {
    let id = request
        .headers()
        .get(&REQUEST_ID)
        .and_then(|value| value.to_str().ok())
        .filter(|id| valid_id(id))
        .map_or_else(|| uuid::Uuid::new_v4().to_string(), str::to_owned);
    let method = request.method().clone();
    let path = request.uri().path().to_owned();
    let span = tracing::info_span!("request", request_id = %id);
    let began = Instant::now();
    let info = RequestInfo {
        id: id.clone(),
        path: path.clone(),
    };

    let mut response = REQUEST
        .scope(info, next.run(request))
        .instrument(span.clone())
        .await;

    let status = response.status().as_u16();
    let duration_ms = u64::try_from(began.elapsed().as_millis()).unwrap_or(u64::MAX);
    span.in_scope(|| {
        if path == "/healthz" || path == "/readyz" {
            tracing::debug!(%method, path, status, duration_ms, "request");
        } else {
            tracing::info!(%method, path, status, duration_ms, "request");
        }
    });
    if let Ok(value) = HeaderValue::from_str(&id) {
        response.headers_mut().insert(&REQUEST_ID, value);
    }
    response
}

/// Sets the headers a JSON API wants on every answer. A page that needs another Content-Security-Policy (the API
/// docs) sets its own. With `hsts` (servers behind HTTPS), adds Strict-Transport-Security.
pub async fn security_headers(State(hsts): State<bool>, request: Request, next: Next) -> Response {
    let mut response = next.run(request).await;
    let headers = response.headers_mut();
    headers
        .entry(header::CONTENT_SECURITY_POLICY)
        .or_insert(HeaderValue::from_static(
            "default-src 'none'; frame-ancestors 'none'",
        ));
    headers.insert(
        header::X_CONTENT_TYPE_OPTIONS,
        HeaderValue::from_static("nosniff"),
    );
    headers.insert(header::X_FRAME_OPTIONS, HeaderValue::from_static("DENY"));
    headers.insert(
        header::REFERRER_POLICY,
        HeaderValue::from_static("no-referrer"),
    );
    headers.insert(
        "cross-origin-opener-policy",
        HeaderValue::from_static("same-origin"),
    );
    if hsts {
        headers.insert(
            header::STRICT_TRANSPORT_SECURITY,
            HeaderValue::from_static("max-age=31536000; includeSubDomains"),
        );
    }
    response
}

/// Lets the listed browser origins call the API. None: no CORS layer, so same origin only.
pub fn cors(origins: &[String]) -> Option<CorsLayer> {
    if origins.is_empty() {
        return None;
    }
    // The config checked each origin; one that is still no header value is left out.
    let origins: Vec<HeaderValue> = origins
        .iter()
        .filter_map(|o| HeaderValue::from_str(o).ok())
        .collect();
    Some(
        CorsLayer::new()
            .allow_origin(AllowOrigin::list(origins))
            .allow_methods([
                Method::GET,
                Method::POST,
                Method::PUT,
                Method::PATCH,
                Method::DELETE,
            ])
            .allow_headers([
                header::AUTHORIZATION,
                header::CONTENT_TYPE,
                REQUEST_ID.clone(),
            ])
            .expose_headers([REQUEST_ID.clone()])
            .allow_credentials(true)
            .max_age(Duration::from_secs(600)),
    )
}

/// Turns a panic in a handler into a logged error and a 500 problem (for `CatchPanicLayer::custom`).
pub fn panic_problem(error: Box<dyn Any + Send + 'static>) -> Response {
    let message = error
        .downcast_ref::<String>()
        .map(String::as_str)
        .or_else(|| error.downcast_ref::<&str>().copied())
        .unwrap_or("unknown panic");
    tracing::error!(panic = message, "panic");
    Problem::new(StatusCode::INTERNAL_SERVER_ERROR, "").into_response()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn request_ids() {
        assert!(valid_id("abc-123_x@y"));
        assert!(!valid_id(""));
        assert!(!valid_id("has space"));
        assert!(!valid_id(&"a".repeat(256)));
    }

    #[test]
    fn no_cors_without_origins() {
        assert!(cors(&[]).is_none());
        assert!(cors(&["https://app.example.com".to_owned()]).is_some());
    }

    #[test]
    fn panics_of_any_payload() {
        assert_eq!(
            panic_problem(Box::new("boom")).status(),
            StatusCode::INTERNAL_SERVER_ERROR
        );
        assert_eq!(panic_problem(Box::new(String::from("boom"))).status(), 500);
        assert_eq!(panic_problem(Box::new(7)).status(), 500);
    }

    #[test]
    fn no_request_outside_one() {
        assert!(current().is_none());
    }
}
