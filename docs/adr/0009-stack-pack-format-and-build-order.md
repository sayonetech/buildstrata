# 9. Stack packs are a pinned `pack.yaml` per stack; generators run only after the person agrees

Status: Accepted (decided by the maintainer on 2026-12-25; scope from the requirements, 24 December)

## Context
Bootstrap generates our layer in each repo: CLAUDE.md, docs, ADRs, hooks, CI and the rest. It does not start the application itself. Several generated files are waiting for one stack's values:
- the format, lint and test commands in `.claude/hooks/commands.sh` and `lefthook.yml`;
- the CI steps, which today print "set this up: no stack pack";
- the `make test` and `make lint` allowlist entries.

Scope was decided earlier: in v1, every backend in the pool (Django, FastAPI, NestJS, Rails, Spring Boot, Go, Rust), plus React with Vite and Next.js, gets the same running base: a health check, a first test, a Dockerfile, a CI job and its commands. Still open were the pack format, how each stack starts, and the build order. Options and sources are in the [research note](../research/2026-12-25-stack-packs.md).

## Decision
- **Format.** One folder per stack, `stack-packs/<stack>/`. It holds:
  - a `pack.yaml`, read by `generate.py` with PyYAML;
  - template files rendered by `render.py`.
- **`pack.yaml` fields.**
  - `id`, and `matches`: the D2 or C2 option text the pack serves.
  - `toolchain`: name, version floor, and the command that checks it; for Node packs also the one pnpm version CI and `packageManager` use.
  - `create`, one of:
    - `generator`: argv lists with the pinned version and every flag needed for no prompts, no install, no git, and no files that overlap our layer;
    - `template`: our own starter files; `starter` globs name the app code, left out where the folder already has an app;
    - `none`.
  - `commands`: install, dev, build, test, lint, format, typecheck and migrate, each as argv (ADR 0010 adds `e2e`).
  - `health`: path and port.
  - Added for batch 2: two optional fields, `create.cwd` (`parent` or `project`, where the generator runs) and `health.port_arg` (the arguments that pass another port to `dev`), and two more toolchains, `ruby-bundler` and `java-maven`.
  - Added for batch 3: two more toolchains, `go` and `rust-cargo`; a `template` pack renders its whole starter from `files/` via `generate.py`.
- **Template files**, in `stack-packs/<stack>/files/`: a Dockerfile, plus the health route and first test where the generator has none, plus `docs/stack-conventions.md` for the project's conventions skill.
- **CI.** A pack has no CI file of its own. The shared `.github/workflows/ci.yml` template is filled from the pack's `commands` (lint, typecheck, test, build); a stack with no pack keeps the "set this up" steps.
- **Go.** The Go pack serves D2 "Gin / Echo / chi" and starts with the standard library's `net/http` router (Go 1.22+). The repo README says so; adding one of those routers is the team's first choice to make, recorded as an ADR.
- **Our layer wins.** A pack always passes the generator's flags that turn off files our layer already writes. Examples: Rails `--skip-ci --skip-docker --skip-kamal`; Nest `--skip-skills --no-observe`; Next `--no-agent-feedback`. A repo never ends up with two CI workflows or two sets of agent rules.
- **Ask first.** Running a generator runs third-party code from the network. Before running any, bootstrap shows the exact commands and asks once. If the person says no, or the toolchain is missing, the repo still gets the pack's commands in hooks, CI and the Makefile, plus a "start the app by hand" note. Generating never installs packages. Nothing installed (`node_modules/`, `.venv/`, caches) is ever copied into a repo. Installing is `make setup`.
- **How each stack starts.**
  - Official generator: Django (`django-admin startproject`), FastAPI (`fastapi-new`), Rails (`rails new --api`), Spring Boot (start.spring.io), NestJS (`@nestjs/cli new`), React with Vite (`create-vite`), Next.js (`create-next-app`).
  - Our own small starter: Go (`net/http`, no framework) and Rust (Axum).
  - Every other stack starts by hand, with our layer. (Replaced by [ADR 0047](0047-a-part-with-no-starter-gets-a-project-pack.md).)
- **Node floor** for every Node-based pack: 22.22.3, or 24.15 on the 24 line. This is the highest floor among the Node-based packs (the Nest generators).
- **Build order.** Three PRs, each with smoke tests:
  1. FastAPI, NestJS, Next.js.
  2. Django, Rails, Spring Boot, React with Vite.
  3. The Go and Rust starter templates.

## Options considered
- **Our own `pack.yaml` (chosen).** It needs no new dependency and reuses `render.py`. Any agent can read it as plain data. It borrows only ideas: Copier's trust gate and argv commands, Taskfile's named commands, Railpack's toolchain plus start command.
- **A Copier template per stack (runner-up).** Rejected:
  - it adds a dependency and a second template engine (Jinja2);
  - running a generator still needs `_tasks` with `--trust`, the same gate with more machinery;
  - its answers file would duplicate `project-profile.yaml`.
- **Cookiecutter.** Rejected: same reasons. Commands live only in hook scripts.
- **The full-stack FastAPI template as the FastAPI start.** Rejected for v1: it is a template repo, not a generator, much heavier than a running base, and its MIT notice would have to be kept in client code.
- **Hand-written starters for every stack.** Rejected: they drift from upstream and copy what official generators already do.

## Consequences
- Pinned generator versions go stale quickly; two were released in the last six weeks. Each pack gets a CI smoke test that generates, installs, runs the first test and calls the health route. It needs the network, so it runs on a schedule and when the pack changes, not on every PR. Who bumps the generator pins stays open (roadmap, open question 4, now extended to cover them).
- Not yet confirmed, and what the first pack PR must prove by running each generator: that prompts stay off inside Claude Code's terminal; whether `fastapi-new` and `create-next-app` work offline (if not, "no network" falls back to "start by hand"); and, for Rails (batch 2), the `rails _<version>_ new` pinning syntax and what `--api` generates for tests.
- No generator states a licence for the code it writes. Where a generator writes a licence field (Nest writes `UNLICENSED`), the pack sets it from the project's ownership answer (A13).
- The generated `commands.sh`, `lefthook.yml`, CI and README stop printing "set this up" for stacks with a pack.
- The first PR covers the golden test project's API and web repos (FastAPI, Next.js). Its mobile (Flutter) and infrastructure (Terraform) repos stay without a pack until the mobile and infrastructure build step.
- Mobile starters (Flutter, React Native) are a later build step and are not covered here.
