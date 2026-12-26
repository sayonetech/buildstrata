# 0015. Coverage gates: one checker over each stack's standard report

Status: Accepted

Date: 2026-12-26

## Context

Issue #54: the generated CI's job was named "Unit tests and coverage gate", but no stack pack measured coverage, so a profile saying 85% passed CI at any coverage. The target comes from H1 (backend), H1b (web) and H1c (mobile). Research: [docs/research/2026-12-26-coverage-gates.md](../research/2026-12-26-coverage-gates.md).

## Decision

1. **Each pack names a coverage run and its report** (`coverage` in `pack.yaml`): the tool runs the unit tests once and writes a standard report. pytest-cov 7.1.0 (Cobertura) for FastAPI and Django; @vitest/coverage-v8 5.1.2 (lcov) for NestJS, Next.js and React + Vite; SimpleCov 1.3.3 for Rails (in the Gemfile's default group, since `bundle add --group` writes a hash style RuboCop rejects; `.simplecov` starts it only when `COVERAGE` is set, so a production image carries the gem but never runs it); JaCoCo 0.8.16 for Spring Boot; Go's own profile; cargo-llvm-cov 0.9.4 (lcov) for Rust. No generator file is changed.
2. **One checker decides**: `scripts/check-coverage.py`, generated into each repo with `.buildstrata/coverage.json`. It reads the report, counts the files in scope and fails below the target. Same globs, same rules, same message for every stack.
3. **The answer sets the target and scope** (`data/coverage-targets.yaml`, option text copied exactly): a percentage sets a gate; "Not mandated" and "Bigger features only" set none. "On business logic" and "on hooks, utils and state logic" measure the pack's `logic` globs; the others measure its `all` globs. Tests and entry points (`exclude`) never count.
4. **Where logic goes** is the pack's `logic` globs, and the repo's CLAUDE.md says so: `services/` or `domain/` (FastAPI, Rust: `src/services`, `src/domain`), `services.py` (Django), `*.service.ts` (NestJS), `app/models` and `app/services` (Rails), `*Service.java`, `service/`, `domain/` (Spring Boot), `internal/` (Go), `hooks/`, `lib/`, `utils/`, `store/` (web).
5. **Nothing in scope yet passes, and says so**; a missing report fails.
6. There is a gate only when CI runs the unit tests (N2 includes "Unit tests"). CI's job is named "Unit tests and coverage gate" only when the repo has a gate. `make coverage` runs the same two steps. The README's TODO stays only where an answer asks for a target and no gate was generated (an `apps` repo; a stack with no pack has no TODO either, since no unit-test job is generated for it). Claude asks before editing the gate's two files, and the Auto mode sandbox cannot write them.

## Options considered

- **Each tool's own threshold**: needs `pom.xml` rules and `test_helper.rb` code (generator files), a shell script for Go, and fails a fresh repo on Go, Rust and Python when the scope is empty.
- **No gate, only a report in CI**: does not meet the issue.

## Consequences

- Entry points and wiring are left out of every scope: `main.go`, `src/main.rs`, `main.ts`, NestJS `*.module.ts`, `main.tsx`, `manage.py`, `wsgi.py`, `asgi.py`, `*Application.java`, Next.js `layout.tsx` and `page.tsx` (the H1b answer says the UI is covered by component and end-to-end tests). Code put there is not measured; the stack conventions keep them to wiring. The Go and Rust entry points are excluded at the root only, so a second binary such as `cmd/x/main.go` is counted.
- Go counts statements, as `go tool cover` does; the others count lines.
- Rails' coverage run uses one test process (`PARALLEL_WORKERS=1`), so it is slower than `make test` on a large suite. It sets `CI=1` so Rails eager-loads on a developer's machine as in CI, and both count the same files.
- A scope with no code yet passes and says so, so a fresh repo passes on day one. A team whose logic lives outside the `logic` folders measures nothing until it moves it there or edits `.buildstrata/coverage.json`.
- Rust needs `cargo-llvm-cov` on the developer's machine for `make coverage` (`.buildstrata/tools.json`, doctor), and `llvm-tools-preview` in `rust-toolchain.toml`.
- The checker is ours to maintain; its parsers are tested with a sample report of each format. Python repos keep ruff off it (`--extend-exclude`), since their format check would rewrite a file the settings guard.
- An `apps` repo (several apps in one repo) has no gate yet.
