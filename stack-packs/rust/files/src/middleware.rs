//! What every request goes through: the request id and access log, security headers, CORS, rate limits and panic
//! recovery.

use std::any::Any;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr, SocketAddr};
use std::num::NonZeroU32;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{Duration, Instant};

use axum::extract::{ConnectInfo, Request, State};
use axum::http::{HeaderName, HeaderValue, Method, StatusCode, header};
use axum::middleware::Next;
use axum::response::{IntoResponse, Response};
use governor::clock::{Clock, DefaultClock};
use governor::state::keyed::HashMapStateStore;
use governor::{Quota, RateLimiter};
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

/// One token bucket per client address (governor, in this process's memory).
type Buckets = RateLimiter<IpAddr, HashMapStateStore<IpAddr>, DefaultClock>;

/// Rate limits per client: `per_minute` requests at once, then one every 1/`per_minute` of a minute.
///
/// A layer of the whole router (`src/app.rs`), so it counts each request before routing: every route is covered
/// however it was added, and unknown paths count too. The paths in `exempt` (the probes) never are. The client is
/// the connection's address; with `trust_proxy`, the last address in `X-Forwarded-For`, which the load balancer in
/// front of the app appends (the earlier ones come from the client and can be anything). An IPv6 client counts by
/// its /64 ([`client_key`]).
///
/// Counts live in this process: with several instances each one counts on its own, so a client gets the limit
/// once per instance. A shared limit needs a shared store (Redis), in front of the app or here.
pub struct RateLimit {
    buckets: Buckets,
    per_minute: u32,
    trust_proxy: bool,
    exempt: &'static [&'static str],
    seen: AtomicU64,
    /// Set once an unreadable `X-Forwarded-For` hop was logged: see [`RateLimit::client`].
    warned: AtomicBool,
}

impl RateLimit {
    /// A limit of `per_minute` requests per client (0 counts as 1).
    pub fn new(per_minute: u32, trust_proxy: bool, exempt: &'static [&'static str]) -> Self {
        let per_minute = per_minute.max(1);
        let quota = Quota::per_minute(NonZeroU32::new(per_minute).unwrap_or(NonZeroU32::MIN));
        Self {
            buckets: RateLimiter::hashmap(quota),
            per_minute,
            trust_proxy,
            exempt,
            seen: AtomicU64::new(0),
            warned: AtomicBool::new(false),
        }
    }

    /// The key of the client of `request`: see [`client_key`]. When the proxy's `X-Forwarded-For` hop is not an
    /// address (or not text), the request counts by the connection's address, the proxy's, so all such requests
    /// share one bucket until the proxy's format is fixed: that is logged once per limiter.
    fn client(&self, request: &Request) -> IpAddr {
        if self.trust_proxy
            && let Some(value) = request
                .headers()
                .get_all("x-forwarded-for")
                .iter()
                .next_back()
        {
            let hop = value
                .to_str()
                .ok()
                .and_then(|value| value.rsplit(',').next())
                .map(str::trim);
            if let Some(address) = hop.and_then(parse_hop) {
                return client_key(address);
            }
            if !self.warned.swap(true, Ordering::Relaxed) {
                // the hop comes from the request: logged short
                let shown: String = hop.unwrap_or("(not text)").chars().take(64).collect();
                tracing::warn!(
                    hop = ?shown,
                    "rate limit: the last X-Forwarded-For address cannot be read; counting by the connection's address"
                );
            }
        }
        client_key(
            request
                .extensions()
                .get::<ConnectInfo<SocketAddr>>()
                .map_or(IpAddr::V4(Ipv4Addr::UNSPECIFIED), |info| info.0.ip()),
        )
    }

    /// `None` when the request may go, else how long the client must wait.
    fn take(&self, client: IpAddr) -> Option<Duration> {
        // A bucket left alone for a minute is full again, the same as a new one: drop those now and then.
        if self.seen.fetch_add(1, Ordering::Relaxed) % 1024 == 1023 {
            self.buckets.retain_recent();
            self.buckets.shrink_to_fit();
        }
        self.buckets
            .check_key(&client)
            .err()
            .map(|not_until| not_until.wait_time_from(self.buckets.clock().now()))
    }
}

/// A forwarded hop as an address, with or without a port: `203.0.113.9`, `203.0.113.9:5000`, `2001:db8::1`,
/// `[2001:db8::1]:443` or `[2001:db8::1]`. An IPv6 zone (`fe80::1%eth0`) is dropped, as Go's netip reads it.
fn parse_hop(hop: &str) -> Option<IpAddr> {
    let hop = hop.trim();
    let hop = match hop.find('%') {
        Some(at) => {
            let end = hop[at..].find(']').map_or(hop.len(), |close| at + close);
            format!("{}{}", &hop[..at], &hop[end..])
        }
        None => hop.to_owned(),
    };
    let hop = hop.as_str();
    hop.parse::<IpAddr>()
        .ok()
        .or_else(|| hop.parse::<SocketAddr>().ok().map(|socket| socket.ip()))
        .or_else(|| hop.strip_prefix('[')?.strip_suffix(']')?.parse().ok())
}

/// The bucket key of an address: an IPv4-mapped IPv6 address as IPv4, and an IPv6 address by its /64, which one
/// host or one subscriber gets whole, so stepping through it gives no new buckets.
fn client_key(address: IpAddr) -> IpAddr {
    match address.to_canonical() {
        IpAddr::V6(v6) => IpAddr::V6(Ipv6Addr::from(u128::from(v6) & !u128::from(u64::MAX))),
        v4 => v4,
    }
}

/// The rate-limit middleware (for `from_fn_with_state` with an `Arc<RateLimit>`): over the limit, a 429 problem
/// with `Retry-After`.
pub async fn rate_limit(
    State(limit): State<Arc<RateLimit>>,
    request: Request,
    next: Next,
) -> Response {
    if limit.exempt.contains(&request.uri().path()) {
        return next.run(request).await;
    }
    match limit.take(limit.client(&request)) {
        None => next.run(request).await,
        Some(wait) => {
            let seconds = wait.as_secs_f64().ceil().max(1.0).to_string();
            let mut response = Problem::new(
                StatusCode::TOO_MANY_REQUESTS,
                format!("Too many requests: {} a minute.", limit.per_minute),
            )
            .into_response();
            if let Ok(value) = HeaderValue::from_str(&seconds) {
                response.headers_mut().insert(header::RETRY_AFTER, value);
            }
            response
        }
    }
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

    fn request_from(address: &str, forwarded: Option<&str>) -> Request {
        let mut request = Request::new(axum::body::Body::empty());
        request
            .extensions_mut()
            .insert(ConnectInfo(address.parse::<SocketAddr>().unwrap()));
        if let Some(value) = forwarded {
            request
                .headers_mut()
                .insert("x-forwarded-for", HeaderValue::from_str(value).unwrap());
        }
        request
    }

    #[test]
    fn rate_limit_clients() {
        let direct = RateLimit::new(1, false, &[]);
        let proxied = RateLimit::new(1, true, &[]);
        let request = request_from("10.0.0.1:5000", Some("6.6.6.6, 203.0.113.9"));
        assert_eq!(
            direct.client(&request),
            "10.0.0.1".parse::<IpAddr>().unwrap()
        );
        assert_eq!(
            proxied.client(&request),
            "203.0.113.9".parse::<IpAddr>().unwrap()
        );
        let bad = request_from("10.0.0.1:5000", Some("not-an-address"));
        assert_eq!(proxied.client(&bad), "10.0.0.1".parse::<IpAddr>().unwrap());
        let unknown = Request::new(axum::body::Body::empty());
        assert_eq!(direct.client(&unknown), IpAddr::V4(Ipv4Addr::UNSPECIFIED));
        let with_port = request_from("10.0.0.1:5000", Some("203.0.113.9:4711"));
        assert_eq!(
            proxied.client(&with_port),
            "203.0.113.9".parse::<IpAddr>().unwrap()
        );
        let v6_peer = request_from("[2001:db8::5]:5000", None);
        assert_eq!(
            direct.client(&v6_peer),
            "2001:db8::".parse::<IpAddr>().unwrap()
        );
    }

    /// #107: one client is one key, however its address is written, and an IPv6 client cannot step through its /64.
    #[test]
    fn rate_limit_keys() {
        let key = |hop: &str| parse_hop(hop).map(client_key).map(|a| a.to_string());
        for (hop, want) in [
            ("203.0.113.9", "203.0.113.9"),
            (" 203.0.113.9:4711", "203.0.113.9"),
            ("::ffff:203.0.113.9", "203.0.113.9"),
            ("[::ffff:203.0.113.9]:1", "203.0.113.9"),
            ("2001:db8::1", "2001:db8::"),
            ("2001:db8::2", "2001:db8::"),
            ("[2001:db8::1]", "2001:db8::"),
            ("[2001:db8::1]:443", "2001:db8::"),
            ("2001:db8:0:1::1", "2001:db8:0:1::"),
            ("fe80::1%eth0", "fe80::"),
            ("[fe80::1%eth0]:443", "fe80::"),
        ] {
            assert_eq!(key(hop).as_deref(), Some(want), "{hop}");
        }
        for hop in ["", "unknown", "203.0.113.9:x", "[2001:db8::1"] {
            assert_eq!(key(hop), None, "{hop}");
        }
    }

    /// PR #109 review: an unreadable hop, or one that is not text, counts by the connection and is logged once.
    #[test]
    fn rate_limit_unreadable_hops() {
        let peer = "10.0.0.1".parse::<IpAddr>().unwrap();
        let proxied = RateLimit::new(1, true, &[]);
        assert!(!proxied.warned.load(Ordering::Relaxed));
        let bad = request_from("10.0.0.1:5000", Some("unknown"));
        assert_eq!(proxied.client(&bad), peer);
        assert!(proxied.warned.load(Ordering::Relaxed));
        assert_eq!(proxied.client(&bad), peer);
        let fresh = RateLimit::new(1, true, &[]);
        let mut binary = request_from("10.0.0.1:5000", None);
        binary.headers_mut().insert(
            "x-forwarded-for",
            HeaderValue::from_bytes(b"\xff\xfe").unwrap(),
        );
        assert_eq!(fresh.client(&binary), peer);
        assert!(fresh.warned.load(Ordering::Relaxed));
        // a readable hop warns of nothing
        let fine = RateLimit::new(1, true, &[]);
        let _ = fine.client(&request_from("10.0.0.1:5000", Some("203.0.113.9")));
        assert!(!fine.warned.load(Ordering::Relaxed));
    }

    #[test]
    fn rate_limit_buckets() {
        let limit = RateLimit::new(2, false, &[]);
        let a = "192.0.2.1".parse().unwrap();
        assert!(limit.take(a).is_none() && limit.take(a).is_none());
        let wait = limit.take(a).unwrap();
        assert!(
            wait > Duration::ZERO && wait <= Duration::from_secs(30),
            "{wait:?}"
        );
        assert!(limit.take("192.0.2.2".parse().unwrap()).is_none());
        // Many requests: idle buckets are swept now and then without losing the busy ones' counts.
        for _ in 0..2048 {
            let _ = limit.take(a);
        }
        assert!(limit.take(a).is_some());
        assert_eq!(RateLimit::new(0, false, &[]).per_minute, 1);
    }

    #[test]
    fn no_request_outside_one() {
        assert!(current().is_none());
    }
}
