//! API errors as RFC 9457 problem details (`application/problem+json`).
//!
//! Return `Err(Problem::new(StatusCode::NOT_FOUND, "No booking 42."))` from a handler; take a JSON body with
//! [`JsonBody`], whose bad input answers 400, 415 or 422 in the same form. `instance` (the path) and `request_id`
//! are filled in from the request.

use axum::extract::FromRequest;
use axum::extract::rejection::JsonRejection;
use axum::http::{StatusCode, header};
use axum::response::{IntoResponse, Response};
use serde::{Deserialize, Serialize};
use utoipa::ToSchema;

use crate::middleware;

/// The media type of every error answer.
pub const CONTENT_TYPE: &str = "application/problem+json";

/// One bad field of the input.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, ToSchema)]
pub struct FieldError {
    /// Where the value is, such as `body.email`.
    pub location: String,
    /// What is wrong with it.
    pub message: String,
}

/// An error answer (RFC 9457).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize, ToSchema)]
pub struct Problem {
    /// A URI naming the kind of problem; `about:blank` means the status says it all.
    #[serde(rename = "type")]
    pub kind: String,
    /// The status's name, such as "Not Found".
    pub title: String,
    /// The HTTP status code.
    pub status: u16,
    /// What went wrong, for a person to read.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub detail: Option<String>,
    /// The path of the request.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub instance: Option<String>,
    /// A stable code for programs, such as `not_found` or `invalid`.
    pub code: String,
    /// The request's id (also in the `X-Request-ID` header and the logs).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub request_id: Option<String>,
    /// The bad fields, for an `invalid` answer.
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub errors: Vec<FieldError>,
}

/// The code for a status: `invalid` for 422, `rate_limited` for 429, `server_error` for any 5xx, else its name in
/// snake case.
pub fn code(status: StatusCode) -> String {
    match status.as_u16() {
        422 => "invalid".to_owned(),
        429 => "rate_limited".to_owned(),
        500..=599 => "server_error".to_owned(),
        _ => status
            .canonical_reason()
            .unwrap_or("error")
            .to_lowercase()
            .replace(|c: char| !c.is_ascii_alphanumeric(), "_"),
    }
}

impl Problem {
    /// A problem with this status and detail.
    pub fn new(status: StatusCode, detail: impl Into<String>) -> Self {
        Self {
            kind: "about:blank".to_owned(),
            title: status.canonical_reason().unwrap_or("Error").to_owned(),
            status: status.as_u16(),
            detail: Some(detail.into()).filter(|d: &String| !d.is_empty()),
            instance: None,
            code: code(status),
            request_id: None,
            errors: Vec::new(),
        }
    }

    /// The same problem with the bad fields listed.
    #[must_use]
    pub fn with_errors(mut self, errors: Vec<FieldError>) -> Self {
        self.errors = errors;
        self
    }
}

impl IntoResponse for Problem {
    fn into_response(mut self) -> Response {
        if let Some(request) = middleware::current() {
            self.instance.get_or_insert(request.path);
            self.request_id.get_or_insert(request.id);
        }
        let status = StatusCode::from_u16(self.status).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR);
        let body = serde_json::to_vec(&self).unwrap_or_default();
        (status, [(header::CONTENT_TYPE, CONTENT_TYPE)], body).into_response()
    }
}

impl From<JsonRejection> for Problem {
    fn from(rejection: JsonRejection) -> Self {
        let status = rejection.status();
        let detail = rejection.body_text();
        let problem = Self::new(status, detail.clone());
        if status == StatusCode::UNPROCESSABLE_ENTITY {
            problem.with_errors(vec![FieldError {
                location: "body".to_owned(),
                message: detail,
            }])
        } else {
            problem
        }
    }
}

/// A JSON request body whose bad input answers as a [`Problem`] (axum's `Json` answers in plain text).
#[derive(Debug, FromRequest)]
#[from_request(via(axum::Json), rejection(Problem))]
pub struct JsonBody<T>(pub T);

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn codes() {
        assert_eq!(code(StatusCode::NOT_FOUND), "not_found");
        assert_eq!(code(StatusCode::UNPROCESSABLE_ENTITY), "invalid");
        assert_eq!(code(StatusCode::TOO_MANY_REQUESTS), "rate_limited");
        assert_eq!(code(StatusCode::BAD_GATEWAY), "server_error");
        assert_eq!(code(StatusCode::METHOD_NOT_ALLOWED), "method_not_allowed");
        assert_eq!(code(StatusCode::from_u16(499).unwrap()), "error");
    }

    #[test]
    fn new_problem() {
        let problem = Problem::new(StatusCode::CONFLICT, "Taken.");
        assert_eq!(problem.title, "Conflict");
        assert_eq!(problem.status, 409);
        assert_eq!(problem.detail.as_deref(), Some("Taken."));
        assert_eq!(Problem::new(StatusCode::CONFLICT, "").detail, None);
    }

    #[tokio::test]
    async fn answers_as_problem_json_outside_a_request() {
        let response = Problem::new(StatusCode::NOT_FOUND, "Gone.").into_response();
        assert_eq!(response.status(), StatusCode::NOT_FOUND);
        assert_eq!(response.headers()[header::CONTENT_TYPE], CONTENT_TYPE);
        let body = http_body_util::BodyExt::collect(response.into_body())
            .await
            .unwrap()
            .to_bytes();
        let value: serde_json::Value = serde_json::from_slice(&body).unwrap();
        assert_eq!(
            value,
            serde_json::json!({
                "type": "about:blank", "title": "Not Found", "status": 404, "detail": "Gone.", "code": "not_found",
            })
        );
    }
}
