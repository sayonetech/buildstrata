//! Logging with `tracing`: text, or one JSON object per line (`LOG_FORMAT=json`), at `LOG_LEVEL`. Every line
//! logged while a request is handled carries its `request_id` (in the `span` object of a JSON line).
//!
//! Log ids, not personal data. `tracing` has no masking of its own: never put a personal or secret value in a
//! field, or wrap it in [`Redacted`], which prints `[REDACTED]`:
//!
//! ```ignore
//! tracing::info!(booking_id = %id, "booking created");          // good
//! tracing::info!(email = %Redacted(&email), "login");           // email=[REDACTED]
//! ```

use std::fmt;

use tracing::Subscriber;
use tracing_subscriber::fmt::MakeWriter;
use tracing_subscriber::layer::SubscriberExt;
use tracing_subscriber::{EnvFilter, Layer, Registry};

/// What a masked value prints as.
pub const REDACTED: &str = "[REDACTED]";

/// A value that never reaches a log line: `Debug` and `Display` print `[REDACTED]`.
pub struct Redacted<T>(pub T);

impl<T> fmt::Debug for Redacted<T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(REDACTED)
    }
}

impl<T> fmt::Display for Redacted<T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(REDACTED)
    }
}

/// The subscriber: the level filter, then text or JSON to `writer`, then `extra` (Sentry's layer, when it is on).
/// An invalid `level` falls back to `info` (the config refuses one at startup).
pub fn subscriber<W>(
    level: &str,
    json: bool,
    writer: W,
    extra: Option<Box<dyn Layer<Registry> + Send + Sync>>,
) -> impl Subscriber
where
    W: for<'a> MakeWriter<'a> + Send + Sync + 'static,
{
    let filter = EnvFilter::try_new(level).unwrap_or_else(|_| EnvFilter::new("info"));
    let output = if json {
        tracing_subscriber::fmt::layer()
            .json()
            .flatten_event(true)
            .with_current_span(true)
            .with_span_list(false)
            .with_writer(writer)
            .boxed()
    } else {
        tracing_subscriber::fmt::layer()
            .with_ansi(false)
            .with_writer(writer)
            .boxed()
    };
    let mut layers = vec![output];
    layers.extend(extra);
    Registry::default().with(layers).with(filter)
}

#[cfg(test)]
mod tests {
    use std::io::Write;
    use std::sync::{Arc, Mutex};

    use super::*;

    #[derive(Clone, Default)]
    struct Buffer(Arc<Mutex<Vec<u8>>>);

    impl Write for Buffer {
        fn write(&mut self, bytes: &[u8]) -> std::io::Result<usize> {
            self.0.lock().unwrap().write(bytes)
        }
        fn flush(&mut self) -> std::io::Result<()> {
            Ok(())
        }
    }

    impl<'a> MakeWriter<'a> for Buffer {
        type Writer = Self;
        fn make_writer(&'a self) -> Self {
            self.clone()
        }
    }

    impl Buffer {
        fn text(&self) -> String {
            String::from_utf8(self.0.lock().unwrap().clone()).unwrap()
        }
    }

    #[test]
    fn json_line_with_the_request_id_and_a_masked_value() {
        let out = Buffer::default();
        tracing::subscriber::with_default(subscriber("info", true, out.clone(), None), || {
            let span = tracing::info_span!("request", request_id = "req-1");
            let _entered = span.enter();
            tracing::info!(user_id = 7, email = %Redacted("a@example.com"), "signed in");
            tracing::debug!("hidden");
        });
        let line: serde_json::Value = serde_json::from_str(out.text().trim()).unwrap();
        assert_eq!(line["message"], "signed in");
        assert_eq!(line["span"]["request_id"], "req-1");
        assert_eq!(line["email"], REDACTED);
        assert_eq!(line["user_id"], 7);
    }

    #[test]
    fn text_at_a_level() {
        let out = Buffer::default();
        tracing::subscriber::with_default(subscriber("warn", false, out.clone(), None), || {
            tracing::info!("hidden");
            tracing::warn!(token = ?Redacted("t"), "shown");
        });
        let text = out.text();
        assert!(
            text.contains("shown") && text.contains("token=[REDACTED]") && !text.contains("hidden"),
            "{text}"
        );
    }

    #[test]
    fn a_bad_level_falls_back_to_info_and_extra_layers_are_added() {
        let out = Buffer::default();
        let extra = tracing_subscriber::fmt::layer()
            .with_writer(out.clone())
            .boxed();
        tracing::subscriber::with_default(
            subscriber("app=loud", false, out.clone(), Some(extra)),
            || {
                tracing::info!("twice");
            },
        );
        assert_eq!(out.text().matches("twice").count(), 2);
    }
}
