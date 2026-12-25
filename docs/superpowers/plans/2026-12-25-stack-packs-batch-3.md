# Stack packs batch 3 (Go, Rust) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the last two v1 stack packs, Go (`net/http`) and Rust (Axum). They give these stacks the same running base as the other seven: a health check, a first test, a Dockerfile, and CI commands.

**Architecture:** These are the first `create.kind: template` packs. No generator runs: `generate.py` renders the whole starter from `stack-packs/<id>/files/`, the same way it already renders every pack's own files. Batches 1 and 2 built the loader (`packs.py`), the runner (`stackpack.py`), pack values in templates, and the smoke test. This batch adds two toolchains (`go`, `rust-cargo`) and teaches the smoke test, the CI template and the docs about template packs.

**Tech Stack:** Python 3 (stdlib + PyYAML), `render.py` templates, GitHub Actions, Go, Rust/Cargo, Docker.

**Spec:** `docs/adr/0009-stack-pack-format-and-build-order.md` (Accepted), with facts from `docs/research/2026-12-25-stack-packs.md`. Batch 2 plan for patterns: `docs/superpowers/plans/2026-12-25-stack-packs-batch-2.md`.

## Global Constraints

- ADR 0009: "The Go pack serves D2 "Gin / Echo / chi" and starts with the standard library's `net/http` router (Go 1.22+). The repo README says so; adding one of those routers is the team's first choice to make, recorded as an ADR." Rust: "Our own small starter: Go (`net/http`, no framework) and Rust (Axum)."
- Option text is copied from `data/questionnaire.yaml`, never paraphrased: D2 `"Gin / Echo / chi"` and `"Axum"`.
- Versions seen 2026-12-25. Task 1 confirms each one; the value Task 1 records wins.
  - Go `1.27.5` (supported: 1.27, 1.26); golangci-lint `v2.16.0`.
  - Rust stable `1.101.0` (2026-12-22); axum `0.8.9` (MSRV 1.80, MIT); tokio `1.55.0`.
  - `actions/setup-go` v7.1.0; `golangci/golangci-lint-action` v10.0.0.
  - Runtime images `gcr.io/distroless/static-debian13:nonroot` (Go) and `gcr.io/distroless/cc-debian13:nonroot` (Rust).
- Every dependency version is pinned. Rust ships a `Cargo.lock`; Go uses the standard library only, so it has no `go.sum`. Nothing third-party is vendored.
- Every GitHub Action is pinned to a commit SHA, with the version in a comment.
- Every Dockerfile:
  - is multi-stage and runs as non-root;
  - exposes `{{pack.health_port}}`;
  - has a `HEALTHCHECK` that needs no extra package;
  - is wrapped in `{{#if F11 = Dockerfile per app}}`.

  Every `.dockerignore` holds `**/*.pem` and `**/*.key`.
- Each stack's lint and format config files go on the Claude settings guard lists (`ask` and sandbox `denyWrite`), as for the other packs.
- Repo rules (CLAUDE.md): commits signed off (`git commit -s`), Conventional Commits; never edit versions or CHANGELOG.md. `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .` pass at the end of every task.

## Rulings in this plan (the maintainer confirms them at PR review)

1. **A template pack writes a complete starter.** The starter's files are our own code under Apache-2.0, so nothing third-party runs at generation, and bootstrap asks nothing. Dependencies download at `install`, like every pack. The `stackpack.py plan` status `template` changes meaning, from "created by hand" to "starter written by generate.py".
2. **A fixed package name `app`.** The Rust package and binary, and the Go module, are both named `app`, as the Spring pack uses `artifactId=app`. Cargo sorts `Cargo.lock` by name, so a fixed name lets the lock ship as a plain file. The conventions doc says to rename the Go module to the repo's URL before publishing it as a library.
3. **The toolchain version is pinned in the project.** Rust: `rust-toolchain.toml` sets `channel = "{{pack.rust_version}}"` with `clippy` and `rustfmt`, so a new clippy lint cannot break `-D warnings`. Go: `go.mod` has `go {{pack.go_version}}`. The floor is the pin, so templates, CI and Docker read one value.
4. **The binary is its own health check.** Distroless images have no shell, curl or wget, so `app healthcheck` GETs `http://127.0.0.1:$PORT/health` and exits 0 on a 200, 1 otherwise. The Dockerfile's `HEALTHCHECK` runs it.
5. **golangci-lint `v2.16.0` is the Go linter**, with `.golangci.yml` `version: "2"` and the default linters. CI installs it with the pinned `golangci-lint-action`, using `install-only` if Task 1 finds it works, otherwise the release binary with its checksum. Locally, the conventions doc gives the project's recommended binary install. Typecheck is `go vet ./...`.

## Review Focus

1. **An existing Go or Rust app.** A repo that already has `go.mod` or `Cargo.toml` not written by us keeps the file untouched, with `<file>.buildstrata-new` beside it, and `plan` reports `app-exists`. Tested in Task 3.
2. **Re-running generate after the team edits `main.go` or `src/main.rs`.** The edit stays, and the new render goes to `.buildstrata-new`. This is existing manifest behaviour; Task 3 pins it for a template pack file.
3. **`PORT` set to a non-default value.** The server listens there, and `app healthcheck` checks the same port. Tested in Task 4 (unit test) and Task 6 (smoke on a picked port).
4. **`docker stop`.** The server shuts down gracefully on SIGTERM within the 10-second stop timeout, not by being killed. Tested in Task 6 (smoke `--docker-build` runs the image and stops it).
5. **A hyphenated repo name** (`slotwise-api`). Nothing in the starter depends on it (ruling 2), and the rendered files have no `{{` left. Tested in Task 4.

---

### Task 1: Build both starters once in scratch and record the facts

**Files:**
- Modify: `docs/research/2026-12-25-stack-packs.md`. Add a "Runs on 2026-12-25 (batch 3)" section, update "CI and Docker pins", and drop the two Go/Rust lines from "Not verified".

Work in a scratch folder outside the repo. Rust is not installed on this machine: use `docker run --rm -v "$PWD":/w -w /w rust:<Task-1 tag>-slim …`. Do not install Rust on the host.

- [ ] **Step 1: Go.** Write a draft of the Task 4 Go starter (`main.go`, `main_test.go`, `go.mod`, `.golangci.yml`). Record:
  - that `go test ./...`, `go vet ./...` and `golangci-lint run` pass with golangci-lint v2.16.0;
  - that `PORT=8081 go run .` answers `/health` with 200;
  - that `go run . healthcheck` exits 0 while the server is up and 1 when it is down.
- [ ] **Step 2: Rust.** Write a draft of the Task 4 Rust starter (`Cargo.toml` with package `app`, edition 2024, `rust-version`, axum `=0.8.9`, tokio with only the features used, test dev-dependencies at their latest versions; `src/main.rs`; `rust-toolchain.toml`), then run `cargo generate-lockfile`. Record:
  - the resolved versions;
  - the highest MSRV among the dependencies;
  - that `cargo test --locked`, `cargo clippy --all-targets --locked -- -D warnings` and `cargo fmt --check` pass;
  - that `/health` answers 200 on `PORT=3001`;
  - whether rustup on a GitHub `ubuntu-latest` runner installs the `rust-toolchain.toml` channel on its own, or needs `rustup toolchain install` (check the rustup docs or changelog with a date).
- [ ] **Step 3: Pins.** Record from the GitHub API:
  - the commit SHAs of `actions/setup-go` v7.1.0 and `golangci/golangci-lint-action` v10.0.0;
  - whether v10 supports `install-only`.

  Record the Docker tags `golang:<go>-alpine` and `rust:<rust>-slim`, plus the two distroless images. Build both Dockerfile drafts, run each image, and check that its `HEALTHCHECK` turns healthy and that `docker stop` exits within 10 s. Add the golangci-lint install recommendation with its source and date.
- [ ] **Step 4: Commit** with the message `docs(research): record batch 3 starter runs`. If a run contradicts a value in a later task, the recorded value wins. Note the change in the SDD ledger.

### Task 2: Loader: Go and Rust toolchains

**Files:**
- Modify: `skills/bootstrap/scripts/packs.py`, `stack-packs/README.md` (field reference: toolchains, and what a template pack is), `docs/adr/0009-stack-pack-format-and-build-order.md` (one line under Decision: the two toolchains, and that a template pack renders its starter from `files/`)
- Test: `tests/bootstrap/test_packs.py`

**Interfaces:**
- Produces:
  - `TOOLCHAINS` gains `"go"` and `"rust-cargo"`.
  - `pack_values(pack)` adds `pack.go_version` (go: `floor[0]`) and `pack.rust_version` (rust-cargo: `floor[0]`). `VALUE_NAMES` lists both.
  - A `template` pack keeps today's rules: no `run`, `after` or `cwd`; `drop` is optional.

- [ ] **Step 1: Write the failing tests**, reusing the file's fake-pack helper:
  - `test_go_and_rust_toolchains_are_accepted`: no problems.
  - `test_pack_values_go_and_rust_versions`: `pack.go_version == "1.27"` for floor `["1.27"]`, and `pack.rust_version == "1.101.0"` for floor `["1.101.0"]`.
  - `test_template_pack_rejects_run`: a template pack with `run` gives exactly one problem naming `create.run`. This may already pass; keep it as a guard.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests/bootstrap -p test_packs.py`. Expected: the first two FAIL.
- [ ] **Step 3: Implement it in `packs.py`**, and update the README and ADR lines.
- [ ] **Step 4: Run the tests.** Expected: PASS. Then `scripts/check.sh`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): go and rust-cargo toolchains`.

### Task 3: Runner and docs: template packs and existing Go and Rust apps

**Files:**
- Modify: `skills/bootstrap/scripts/stackpack.py` (`APP_FILES` gains `go.mod`, `Cargo.toml`; a template entry whose folder has an app file reports `app-exists`)
- Modify: `skills/bootstrap/references/generation.md` (the `template` row: "the starter is written by generate.py; nothing to run"; the `app-exists` row lists the new marker files), and `skills/bootstrap/SKILL.md` only if it repeats that row
- Test: `tests/bootstrap/test_stackpack.py`, `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: Task 2.
- Produces: `entry()` gives a template pack status `app-exists` when `app_file()` finds a marker, otherwise `template`. `run` still runs only generator packs.

- [ ] **Step 1: Write the failing tests:**
  - `test_existing_go_mod_or_cargo_toml_is_app_exists` (`test_stackpack.py`): with a fake template pack, each file alone makes `plan` report `app-exists`.
  - `test_template_pack_keeps_existing_app_file` (`test_generate.py`): a repo folder that already holds a `go.mod` with other content keeps it byte for byte after `generate.py`, and gets `go.mod.buildstrata-new`.
  - `test_template_pack_keeps_edited_starter_file` (`test_generate.py`): generate, edit `main.go`, generate again. The edit stays, and `main.go.buildstrata-new` appears.
- [ ] **Step 2: Run them.** Expected: the first FAILS. The two generate tests may pass already through the manifest; if so, keep them as guards.
- [ ] **Step 3: Implement it**, and update the docs.
- [ ] **Step 4: Run** `tests/run.sh`. Expected: PASS. Run the `skill-reviewer` agent on `skills/bootstrap`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): template packs and existing Go and Rust apps`.

### Task 4: The Go and Rust packs

**Files:**
- Create: `stack-packs/go/pack.yaml`, and under `stack-packs/go/files/`: `go.mod.tmpl`, `main.go.tmpl`, `main_test.go.tmpl`, `.golangci.yml`, `.gitignore`, `Dockerfile.tmpl`, `.dockerignore`, `docs/stack-conventions.md.tmpl`
- Create: `stack-packs/rust/pack.yaml`, and under `stack-packs/rust/files/`: `Cargo.toml.tmpl`, `Cargo.lock` (Task 1's lock), `rust-toolchain.toml.tmpl`, `src/main.rs.tmpl`, `.gitignore`, `Dockerfile.tmpl`, `.dockerignore`, `docs/stack-conventions.md.tmpl`
- Modify: `stack-packs/README.md` (pack list)
- Test: `tests/bootstrap/test_packs.py`, `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: Tasks 2 and 3, and Task 1's recorded values.
- Produces:

| id | matches | toolchain | commands | health |
|---|---|---|---|---|
| `go` | `["Gin / Echo / chi"]` | go, floor `["<Task 1 Go minor, e.g. 1.27>"]`, check `[go, version]` | install `go mod download`, dev `go run .`, build `go build ./...`, test `go test ./...`, lint `golangci-lint run`, format `go fmt ./...`, typecheck `go vet ./...` | `/health`, 8080 |
| `rust` | `["Axum"]` | rust-cargo, floor `["<Task 1 Rust, e.g. 1.101.0>"]`, check `[cargo, --version]` | install `cargo fetch --locked`, dev `cargo run`, build `cargo build --release --locked`, test `cargo test --locked`, lint `cargo clippy --all-targets --locked -- -D warnings`, format `cargo fmt`, typecheck `cargo check --all-targets --locked` | `/health`, 3000 |

  Both have `create: {kind: template}` and no `port_arg`. Both servers:
  - read `PORT`, falling back to the health port;
  - serve `GET /health` with 200 and a JSON body `{"status":"ok"}`;
  - support the `healthcheck` argument (ruling 4);
  - shut down gracefully on SIGTERM and Ctrl-C.

  Each test calls `/health` in-process: Go with `httptest`, Rust with `tower::ServiceExt::oneshot` on the router.

- [ ] **Step 1: Write the failing tests.**
  - `test_packs.py`: `test_batch_3_packs_load` asserts the ids `go` and `rust` load with no problems, that `pack_for("Gin / Echo / chi", packs)["id"] == "go"`, and that `pack_for("Axum", packs)["id"] == "rust"`.
  - `test_generate.py`: `test_batch_3_pack_files_render`. For a one-repo profile per pack, with the repo named `slotwise-api`:
    - `generate.py` writes `Dockerfile`, `docs/stack-conventions.md` and the starter files, with no `{{` left;
    - `rust-toolchain.toml` contains the floor;
    - the Go conventions doc names Gin, Echo and chi, and says that choosing one is recorded as an ADR.
- [ ] **Step 2: Run them.** Expected: FAIL (the packs are missing).
- [ ] **Step 3: Write both packs and their files** from the table, the rulings and Task 1's drafts. Each `stack-conventions.md` says:
  - how to start the app;
  - where the health route is;
  - what the first test checks;
  - how to install the linter (Go).
- [ ] **Step 4: Run the tests.** Expected: PASS. Then render each pack into scratch, and run its test, lint and format check there: Go on the host, Rust in the `rust` image. Then `scripts/check.sh`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): Go and Rust starter packs`.

### Task 5: Templates use the new toolchains

**Files:**
- Modify: `templates/common/.github/workflows/ci.yml.tmpl`, `templates/common/README.md.tmpl` (sandbox line: `go get` for go, `cargo add` for rust-cargo), `templates/common/.claude/settings.json.tmpl` (guard `.golangci.yml`, `.golangci.yaml`, `rustfmt.toml`, `.rustfmt.toml`, `clippy.toml`, `.clippy.toml`, `.cargo/config.toml`, `rust-toolchain.toml` in `ask` and `denyWrite`), and any other template that branches on `pack.toolchain` (`grep -rn 'pack.toolchain' templates`)
- Modify: `tests/bootstrap/golden/` (regenerated)
- Test: `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: `pack.go_version`, `pack.rust_version`, `pack.id` (Tasks 2 and 4).
- Produces CI that, in every job that installs:
  - for `go`, sets up Go with `actions/setup-go` at the Task 1 SHA (`go-version: "{{pack.go_version}}"`, `cache: true`), and installs golangci-lint `v2.16.0` in the lint job (ruling 5);
  - for `rust-cargo`, gets the pinned toolchain the way Task 1 found works (`rustup toolchain install` if needed).

- [ ] **Step 1: Write the failing tests** in `test_generate.py`. Rendering `ci.yml` for each pack must give:
  - for `go`: `actions/setup-go@` and `go-version: "<floor>"`, plus golangci-lint `v2.16.0` in the lint job;
  - for `rust`: a step that installs the toolchain before the first `cargo` command, and no `setup-node` or `setup-uv`;
  - for both: no "set this up" or "not set for this stack" text, with the default N2 from `defaults/house-defaults.yaml`. The output parses with `yaml.safe_load`, and `settings.json` lists `./.cargo/config.toml` under `denyWrite`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Edit the templates.**
- [ ] **Step 4: Run the tests.** Expected: PASS. Regenerate the golden tree with `UPDATE_GOLDEN=1 python3 -m unittest discover -s tests/bootstrap -p test_generate.py`, then read its diff: only the guard lists may change. Run `tests/run.sh`, and `actionlint` on both rendered `ci.yml` files if it is installed.
- [ ] **Step 5: Commit** with the message `feat(templates): CI, README and guards for Go and Rust stack packs`.

### Task 6: Smoke tests, workflow, docs, PR

**Files:**
- Modify: `tests/stackpacks/smoke.py`. A template pack skips the `create` step and the `stack.json` check. With `--docker-build`, it also runs the image, waits for the `HEALTHCHECK` to report healthy, then times `docker stop` and fails above 10 s.
- Modify: `.github/workflows/stack-packs.yml`. The matrix adds `go` and `rust`; the Go and Rust setup steps are guarded by `if: matrix.pack == …`, at the Task 1 SHAs, and golangci-lint is installed for `go`.
- Modify: `docs/maintainers/ci.md` (smoke needs: Go, Rust), `docs/roadmap.md` (stack packs row: all nine built), `README.md` if it lists the supported stacks.

- [ ] **Step 1: Run the smoke tests:** `uv run --no-project --with pyyaml python3 tests/stackpacks/smoke.py go --docker-build`, and the same for `rust`. Rust has no host toolchain here, so record it in the ledger and the PR; CI runs it. Expected for go: every step ok, the health check returns 200 on a picked port, the image turns healthy, and `docker stop` exits in under 10 s.
- [ ] **Step 2: Re-run one generator pack** (`fastapi`) to show the template branch kept batch 1 working.
- [ ] **Step 3: Run** `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .`.
- [ ] **Step 4: Commit** with the message `test(stack-packs): smoke tests for the Go and Rust packs`.
- [ ] **Step 5: Push and open the PR** from `.github/PULL_REQUEST_TEMPLATE.md`. Title: `feat(bootstrap): stack packs batch 3 (Go, Rust)`.
  - Mark the summary as agent-written. Set the reviewer to "Nobody yet" and leave the human-review box unticked.
  - List the five rulings for the maintainer to confirm.
  - Link the Stack packs workflow run, and do not call the PR ready until both new matrix jobs pass.
