//! The API's operations, served under `/api/v1`. Each one is a handler with a `#[utoipa::path]` attribute, added
//! here with `routes!`, so the OpenAPI document (`/api/v1/schema`, `openapi.yaml`) describes it:
//!
//! ```ignore
//! #[derive(serde::Serialize, utoipa::ToSchema)]
//! pub struct Booking { id: u64 }
//!
//! /// Get one booking.
//! #[utoipa::path(get, path = "/bookings/{id}", responses(
//!     (status = 200, body = Booking),
//!     (status = 404, body = Problem, content_type = "application/problem+json"),
//! ))]
//! async fn get_booking(Path(id): Path<u64>) -> Result<Json<Booking>, Problem> { ... }
//!
//! OpenApiRouter::new().routes(routes!(get_booking))
//! ```
//!
//! After adding or changing one, run `cargo run --bin openapi > openapi.yaml` (a test fails until you do).

use utoipa_axum::router::OpenApiRouter;

use crate::app::AppState;

/// The API's routes, relative to `/api/v1`.
pub fn router() -> OpenApiRouter<AppState> {
    OpenApiRouter::new()
}
