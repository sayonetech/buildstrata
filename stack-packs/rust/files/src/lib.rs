//! The app as a library: `main.rs` only reads the settings and starts it, so tests reach everything here.

pub mod api;
pub mod app;
pub mod config;
pub mod health;
pub mod middleware;
pub mod problem;
pub mod telemetry;
