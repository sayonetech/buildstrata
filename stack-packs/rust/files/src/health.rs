//! The probes: `/healthz` (the process answers) and `/readyz` (what it needs answers too).

use std::collections::BTreeMap;
use std::future::Future;
use std::pin::Pin;
use std::str::FromStr;
use std::sync::Arc;
use std::time::Duration;

use axum::Json;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use serde_json::json;
use sqlx::PgPool;
use sqlx::postgres::{PgConnectOptions, PgPoolOptions};

/// What a readiness check returns: `Err` with the reason when the thing it checks does not answer.
pub type CheckFuture = Pin<Box<dyn Future<Output = Result<(), String>> + Send>>;

/// A readiness check, run on every `/readyz`.
pub type Check = Arc<dyn Fn() -> CheckFuture + Send + Sync>;

/// How long one check may take.
pub const CHECK_TIMEOUT: Duration = Duration::from_secs(2);

/// `/healthz`: the process is up. It checks nothing else, so a database outage does not restart the app.
pub async fn live() -> Json<serde_json::Value> {
    Json(json!({"status": "ok"}))
}

/// `/readyz`: runs every check. All pass: 200 `{"status":"ok"}`; else 503 `{"status":"unavailable"}`. Either way
/// `checks` names each one with `ok` or `error` (the reason goes to the log, not to the caller).
pub async fn ready(checks: Arc<Vec<(&'static str, Check)>>) -> Response {
    let mut results = BTreeMap::new();
    let mut ok = true;
    for (name, check) in checks.iter() {
        let outcome = match tokio::time::timeout(CHECK_TIMEOUT, check()).await {
            Ok(outcome) => outcome,
            Err(_) => Err(format!("no answer in {CHECK_TIMEOUT:?}")),
        };
        if let Err(reason) = outcome {
            tracing::warn!(check = name, reason, "not ready");
            ok = false;
            results.insert(*name, "error");
        } else {
            results.insert(*name, "ok");
        }
    }
    let (status, word) = if ok {
        (StatusCode::OK, "ok")
    } else {
        (StatusCode::SERVICE_UNAVAILABLE, "unavailable")
    };
    let mut body = json!({"status": word});
    if !results.is_empty() {
        body["checks"] = json!(results);
    }
    (status, Json(body)).into_response()
}

/// Whether the URL is one this app's database driver takes (PostgreSQL).
pub fn supported(url: &str) -> bool {
    url.starts_with("postgres://") || url.starts_with("postgresql://")
}

/// How long the server lets one statement run before it cancels it, unless `DATABASE_URL` sets `statement_timeout`
/// itself (`?options=-c%20statement_timeout%3D60s`). A query that needs longer sets its own with
/// `SET LOCAL statement_timeout` in its transaction.
pub const STATEMENT_TIMEOUT: &str = "30s";

/// The connection options for `url`: the URL's own, plus [`STATEMENT_TIMEOUT`] unless it sets one.
fn connect_options(url: &str) -> Result<PgConnectOptions, String> {
    let options = PgConnectOptions::from_str(url)
        .map_err(|_| "DATABASE_URL: not a PostgreSQL URL this app can use".to_owned())?;
    if options
        .get_options()
        .is_some_and(|own| own.contains("statement_timeout"))
    {
        return Ok(options);
    }
    Ok(options.options([("statement_timeout", STATEMENT_TIMEOUT)]))
}

/// A connection pool for `url`. It connects on first use, so the app starts while the database is still down.
/// The error never repeats the URL, which holds the password.
pub fn database(url: &str) -> Result<PgPool, String> {
    Ok(PgPoolOptions::new()
        .max_connections(10)
        .acquire_timeout(CHECK_TIMEOUT)
        .connect_lazy_with(connect_options(url)?))
}

/// The readiness check for the database: `SELECT 1`.
pub fn ping(pool: PgPool) -> Check {
    Arc::new(move || {
        let pool = pool.clone();
        Box::pin(async move {
            sqlx::query("SELECT 1")
                .execute(&pool)
                .await
                .map(|_| ())
                .map_err(|e| e.to_string())
        })
    })
}

#[cfg(test)]
mod tests {
    use http_body_util::BodyExt;

    use super::*;

    fn check(outcome: Result<(), &'static str>) -> Check {
        Arc::new(move || Box::pin(async move { outcome.map_err(str::to_owned) }))
    }

    async fn body(response: Response) -> (StatusCode, serde_json::Value) {
        let status = response.status();
        let bytes = response.into_body().collect().await.unwrap().to_bytes();
        (status, serde_json::from_slice(&bytes).unwrap())
    }

    #[tokio::test]
    async fn ready_without_checks() {
        assert_eq!(
            body(ready(Arc::new(vec![])).await).await,
            (StatusCode::OK, json!({"status": "ok"}))
        );
        assert_eq!(live().await.0, json!({"status": "ok"}));
    }

    #[tokio::test]
    async fn ready_names_each_check() {
        let checks = vec![("cache", check(Ok(()))), ("database", check(Err("down")))];
        assert_eq!(
            body(ready(Arc::new(checks)).await).await,
            (
                StatusCode::SERVICE_UNAVAILABLE,
                json!({"status": "unavailable", "checks": {"cache": "ok", "database": "error"}})
            )
        );
    }

    #[tokio::test(start_paused = true)]
    async fn a_slow_check_fails() {
        let slow: Check = Arc::new(|| Box::pin(std::future::pending()));
        let (status, _) = body(ready(Arc::new(vec![("slow", slow)])).await).await;
        assert_eq!(status, StatusCode::SERVICE_UNAVAILABLE);
    }

    #[tokio::test]
    async fn database_urls() {
        assert!(supported("postgres://u:p@db/app") && supported("postgresql://db/app"));
        assert!(!supported("mysql://db/app"));
        let error = database("postgres://u:secret@db:notaport/app").unwrap_err();
        assert!(!error.contains("secret"), "{error}");
        // Nothing listens on port 1: the check fails, quickly.
        let pool = database("postgres://u:p@127.0.0.1:1/app?connect_timeout=1").unwrap();
        assert!(ping(pool)().await.is_err());
    }

    #[test]
    fn a_statement_timeout_unless_the_url_sets_one() {
        let ours = connect_options("postgres://u:p@db/app").unwrap();
        assert_eq!(ours.get_options(), Some("-c statement_timeout=30s"));
        let own =
            connect_options("postgres://u:p@db/app?options=-c%20statement_timeout%3D60s").unwrap();
        assert_eq!(own.get_options(), Some("-c statement_timeout=60s"));
    }
}
