# 0018. `make seed`: each stack's seed, a stub until the app has models

Status: Accepted

Date: 2026-12-26

## Context

Issue #55 (F16): the default answer promises a "seed command for local and staging; staging has no real personal data (anonymised copies only)", and nothing was generated. Most starters have no models yet. Research: [docs/research/2026-12-26-seed-command.md](../research/2026-12-26-seed-command.md).

## Decision

1. **A `seed` pack command and a `make seed` target**, generated only when F16 is "Seed command…".
2. **Each stack's own way to run it**: Rails `bin/rails db:seed` (the `db/seeds.rb` `rails new` writes); FastAPI and Django `uv run python scripts/seed.py`; NestJS `node src/seed.ts` (Node strips the TypeScript types); Go `go run ./cmd/seed`; Rust `cargo run --bin seed` (with `default-run = "app"`, so `cargo run` still starts the app).
3. **A stub until the app has models**: it prints that there is no seed data yet and exits 0, so `make seed` works on day one. Each stub is left out of the coverage scope.
4. **No stub where there is no fixed place or no database**: Spring Boot (its package comes from Spring Initializr; the README says to add a `CommandLineRunner` under a `seed` profile), Next.js (usually a web app whose API is another repo) and React + Vite. Their README keeps the TODO.
5. **The anonymised staging copy is a README TODO**, naming PostgreSQL Anonymizer and Greenmask for PostgreSQL, and Greenmask (beta) for MySQL: both need per-table rules, and a new repo has no tables.

## Options considered

- **Only a README TODO**: no command to point the team or Claude at.
- **Also an anonymiser config**: nothing to configure before there are tables, and no maintained tool covers MongoDB, DynamoDB, Firestore or SQL Server.

## Consequences

- No fake-data library is added: there is nothing to build yet.
- Seed code must be safe to run twice; the stub and the README say so.
- The pack's `migrate` command still has no Makefile target; that is a separate change.
