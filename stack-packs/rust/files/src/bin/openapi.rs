//! Prints the OpenAPI document: `cargo run --bin openapi > openapi.yaml`.

fn main() {
    print!("{}", app::api::openapi_yaml());
}
