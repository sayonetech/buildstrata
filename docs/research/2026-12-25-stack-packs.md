# Stack packs: what format, how each stack starts, and in what order
Date: 2026-12-25   Needs: (1) `generate.py` can run it with no prompts; (2) every generator and framework version is pinned, so output can be reproduced; (3) nothing third-party is vendored: generators are fetched from upstream at run time; (4) the client can own the generated code; (5) every stack gets the same running base: a health check, a first test, a Dockerfile, a CI job, and the format, lint and test commands the generated hooks already read (`.claude/hooks/commands.sh`, `lefthook.yml`, `ci.yml`); (6) each pack can be smoke-tested in CI; (7) plain data any agent can read, parsed with Python plus PyYAML (already used by the bootstrap scripts); (8) a missing toolchain or no network leads to a clear "start by hand" path, never a broken repo.

Scope was already decided (requirements, 24 December): in v1 every backend in the pool (Django, FastAPI, NestJS, Rails, Spring Boot, Go, Rust), plus React with Vite and Next.js, gets the same running base. Mobile starters (Flutter, React Native) are a later build step and are out of scope here.

All sources were seen on 2026-12-25. Facts come from registry metadata (PyPI, RubyGems, npm, Maven Central, crates.io), from upstream repos and package tarballs, and from the official docs. Packages were downloaded and read for the options below. The batch 1 generators (FastAPI, NestJS, Next.js) were then run; see "Runs on 2026-12-25". Of the others, only one Spring Initializr zip was fetched.

## Options: the pack format

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| Copier template per stack | `copier.yml` declares questions with `when` conditions, `_tasks` and `_migrations`. Tasks run only when the user passes `--trust`, otherwise copier exits with code 4. A string task runs in a shell; a list runs without one ([copier configuring](https://copier.readthedocs.io/en/stable/configuring/)) | MIT | Yes (9.19.2, 2026-12-22) |
| Cookiecutter template per stack | `cookiecutter.json` holds variables only. Commands live in `hooks/pre_gen_project` and `hooks/post_gen_project`, and a non-zero exit aborts the run ([hooks](https://cookiecutter.readthedocs.io/en/stable/advanced/hooks.html)) | BSD-3-Clause | Yes (2.7.1) |
| Dev Container Templates | `devcontainer-template.json` declares `options` (with `type`, `default`, `proposals`) and `${templateOption:x}` placeholders ([spec](https://containers.dev/implementors/templates/)). It does not cover running a generator | Spec CC-BY-4.0 | Yes |
| Taskfile / mise / just | Named commands, e.g. `tasks: {test: {desc, cmds, deps}}` ([Taskfile schema](https://taskfile.dev/docs/reference/schema), [mise tasks](https://mise.jdx.dev/tasks/)). They describe how to run a project, not how to create one | MIT / MIT / CC0 | Yes |
| Buildpacks / Railpack plans | Detection by the files present. Processes are argv arrays ([buildpack spec](https://raw.githubusercontent.com/buildpacks/spec/main/buildpack.md)). Railpack: `provider`, `packages`, `steps.<name>.commands`, `deploy.startCommand` ([railpack config](https://railpack.com/config/file)). Nixpacks is in maintenance mode and points to Railpack ([nixpacks](https://github.com/railwayapp/nixpacks)) | Apache-2.0 / MIT | Yes |
| Our own `pack.yaml`, read by `generate.py` | Borrows ideas only: Copier's trust gate and argv commands; Taskfile's named commands; Railpack's toolchain plus start command. Our existing template renderer (`render.py`) fills the files | Apache-2.0 (ours) | Ours |

## Options: how each stack starts

| Stack | Official generator (pinned, non-interactive) | Overlap with our layer | Needs | Licence |
|---|---|---|---|---|
| Django | `django-admin startproject` (Django 6.1.4, 2026-12-02; LTS 5.2 until Apr 2028; Python ≥3.12) ([PyPI](https://pypi.org/pypi/Django/json), [download](https://www.djangoproject.com/download/), [django-admin](https://docs.djangoproject.com/en/6.1/ref/django-admin/)) | None: `manage.py` and settings only | Python; network only to install Django | BSD-3-Clause |
| FastAPI | `fastapi-new` 0.0.10 (2026-11-13, fastapi org): runs `uv init --bare`, `uv add fastapi[standard]`, then writes `main.py` ([PyPI](https://pypi.org/pypi/fastapi-new/json), [repo](https://github.com/fastapi/fastapi-new)). fastapi 0.168.4, Python ≥3.11. The full-stack template is a GitHub template repo, not a generator, and is much heavier ([repo](https://github.com/fastapi/full-stack-fastapi-template)) | None | `uv`, network | MIT |
| Rails | `rails new --api -d postgresql` (8.1.4.1, 2026-11-04; Ruby ≥3.2) ([RubyGems](https://rubygems.org/api/v1/gems/rails.json), [generators](https://github.com/rails/rails/tree/v8.1.4.1/railties/lib/rails/generators)) | **Large**: Dockerfile, `.github/workflows/ci.yml`, dependabot, `.rubocop.yml`, `bin/ci`, Kamal, and the `/up` health route. Turned off with `--skip-ci`, `--skip-docker`, `--skip-kamal`; a pack may also pass `--skip-rubocop`, `--skip-brakeman`, `--skip-bundler-audit` where our CI runs the same checks | Ruby, network | MIT |
| Spring Boot | `start.spring.io/starter.zip` with `bootVersion`, `javaVersion` and `dependencies=web,actuator` (Boot 4.2.1; Java ≥17). Tested: the zip has `mvnw`, `pom.xml` and one test ([metadata](https://start.spring.io/metadata/client), [requirements](https://docs.spring.io/spring-boot/system-requirements.html)) | Small: one test; a health endpoint comes with actuator | Network; a JDK only to build | Apache-2.0 |
| NestJS | `npx @nestjs/cli@12.1.0 new … --skip-git --skip-install --no-interactive --no-observe --skip-skills` (2026-12-22; see the runs below for the full flag list). ESM and Vitest by default; oxlint and prettier ([first steps](https://github.com/nestjs/docs.nestjs.com/blob/master/content/first-steps.md), [usages](https://github.com/nestjs/docs.nestjs.com/blob/master/content/cli/usages.md)) | Writes `AGENTS.md` always, and `.claude/skills` unless `--skip-skills`. Run without a prompt it sets up NestJS Observe unless `--no-observe`. Unit and e2e specs | Node: the package declares ≥20.11, but the docs ask for ≥22.22.3 for the generators | MIT; the generated `package.json` says `UNLICENSED` |
| React + Vite | `npm create vite@9.4.2 … -- --template react-ts --no-interactive --no-immediate` (2026-12-21; Vite 8.4.6) ([guide](https://github.com/vitejs/vite/blob/main/docs/guide/index.md)) | No test runner, no formatter; oxlint by default | Node ≥22.12 once Vitest is added (Vitest 5.1.2 engines) | MIT |
| Next.js | `npx create-next-app@16.5.3 … --ts --eslint --app --use-pnpm --disable-git --skip-install --yes --no-agent-feedback` (2026-12-17; see the runs below for the full flag list) ([installation](https://github.com/vercel/next.js/blob/canary/docs/01-app/01-getting-started/01-installation.mdx)) | Writes `AGENTS.md`, which `next dev` re-adds if removed; no test runner. The documented Docker path is `output: "standalone"` ([with-docker](https://github.com/vercel/next.js/tree/canary/examples/with-docker)) | Node ≥20.9 | MIT |
| Go | No official web-service generator: `gonew` is "highly experimental" ([gonew](https://pkg.go.dev/golang.org/x/tools/cmd/gonew)). Since Go 1.22, `net/http` routing handles methods and path wildcards, so a starter needs no framework ([routing](https://go.dev/blog/routing-enhancements)). Go 1.27 ([releases](https://go.dev/doc/devel/release)) | — | Go | BSD-3-Clause |
| Rust | No generator beyond `cargo new` ([cargo new](https://doc.rust-lang.org/cargo/commands/cargo-new.html)). Axum 0.8.9 ([crates.io](https://crates.io/api/v1/crates/axum)) | — | Rust | MIT (axum) |

## Findings
- Generators now write files that belong to our layer:
  - Nest writes agent skills and `AGENTS.md`;
  - Next writes `AGENTS.md` and an agent-feedback setting;
  - Rails writes its own CI, Dockerfile and deploy config.
  - Each of these has a flag to turn it off: for Rails `--skip-ci`, `--skip-docker`, `--skip-kamal` (the generator flag list in the sources above). A pack must pass those flags, or the generated repo gets two CI workflows and two sets of agent rules. Nest has no flag for `AGENTS.md`, so the pack drops the file.
- Run without a prompt, some generators do extra work unless told not to:
  - Nest sets up Observe;
  - `create-vite -i` installs and starts a dev server;
  - `create-next-app --yes` reads the developer's saved preferences.

  The exact flags must therefore live in the pack, pinned with the version.
- Several generators install packages or start the dev server unless told otherwise. Generating should not install; installing is a separate, visible step.
- Running a generator means running third-party code fetched from the network on the developer's machine. Copier asks for explicit trust (`--trust`) before it runs any task. Bootstrap should likewise show the exact commands and ask once.
- Node floors differ: Next needs ≥20.9 and Vite `^20.19 || >=22.12` (package `engines`), Vitest `^22.12 || ^24 || >=26` (package `engines`), and the Nest generators v22.22.3+, v24.15+ or v26+ (Nest docs, first steps; its package `engines` says only ≥20.11). The highest of these, from the Nest docs, sets one floor for every Node-based pack: 22.22.3 on the 22 line, 24.15 on the 24 line.
- A health endpoint: Spring has one with actuator (`/actuator/health`), and the Rails generator templates define `/up`. A first test: Spring and Nest generate one. Whether `rails new --api` still generates a test is not confirmed. Django, FastAPI, Vite and Next get both from the pack; Rails gets whichever of the two the smoke test shows is missing.
- `@nestjs/cli` 12.1.0 and `fastapi-new` 0.0.10 were released within the last six weeks, so pinned versions will go stale quickly. Bumping them needs an owner and a smoke test (roadmap open question 4).

## Runs on 2026-12-25

Each pinned command ran in an empty folder outside the repo, with stdin from a pipe and no TTY. macOS, uv 0.8.19, Python 3.14.4, Node 26.15.0, pnpm 12.30.1. `HOME` and the caches were scratch folders.

Corrections to the plan's commands:
- `create-next-app --reset-preferences` does not generate anything. It asks "Would you like to reset the saved preferences?" and exits 0 with an empty folder. Drop the flag.
- `create-next-app --yes` fills every option you leave out from the developer's saved preferences (read in `dist/index.js`). Pass every option. It also saves some of the passed options back to those preferences.
- `create-next-app` writes `AGENTS.md` unless `--no-agents-md` is passed. `next dev` adds it again unless `next.config.ts` sets `agentRules: false` and `experimental.agentUpgrade: false`.
- `nest new --skip-skills` still writes `AGENTS.md`. The pack must drop it.
- `fastapi-new` installs into `.venv` (47 MB). It has no flag to stop this. `UV_NO_SYNC=1` in its environment stops it, and the other files are the same.
- Flags added to the Nest command: `--package-manager pnpm`. Without it, Nest picks npm.
- Flags added to the Next command: `--ts --eslint --app --tailwind --no-src-dir --no-react-compiler --cache-components --use-pnpm --no-agents-md`.
  - `--ts`, `--eslint`, `--app`, `--tailwind`, `--no-src-dir`, `--no-react-compiler` and `--cache-components` match the generator's own recommended defaults (the defaults object, and the line that turns `app` on, in `create-next-app@16.5.3` `dist/index.js`). `--use-pnpm` and `--no-agents-md` are our choices.

### FastAPI

| Point | Result |
|---|---|
| Command | `uvx fastapi-new==0.0.10 <name>` |
| Exit, prompts | 0, none |
| Files | `main.py`, `pyproject.toml`, `README.md`, `uv.lock` |
| Overlap with our layer | `README.md`. No `.gitignore` |
| Installs | Yes, `.venv`. No with `UV_NO_SYNC=1` |
| Offline | Works with a warm uv cache. With an empty cache, exit 2 |
| Name | Writes into `./<name>`. `My_Shop` gives folder `My_Shop`, package `my-shop` |

### NestJS

| Point | Result |
|---|---|
| Command | `npx --yes @nestjs/cli@12.1.0 new <name> --skip-git --skip-install --no-interactive --no-observe --skip-skills --package-manager pnpm` |
| Exit, prompts | 0, none. Without `--package-manager` it picks npm |
| Files | `.gitattributes`, `.oxlintrc.json`, `.prettierrc`, `AGENTS.md`, `README.md`, `nest-cli.json`, `package.json`, `src/` (module, controller, service, `main.ts`, one spec), `test/app.e2e-spec.ts`, `tsconfig.json`, `tsconfig.build.json`, `vitest.config.ts`, `vitest.config.e2e.ts` |
| Overlap with our layer | `README.md`, `AGENTS.md`. No `.gitignore` |
| Installs | No |
| Offline | Works with a warm npm cache. With an empty cache, exit 1 |
| Name | Writes into a lower-case, dashed folder: `MyShop` gives `my-shop`. A lower-case kebab name is kept as is |
| Node 22.17.1 | Generates, with no warning |

### Next.js

| Point | Result |
|---|---|
| Command | `npx --yes create-next-app@16.5.3 <name> --ts --eslint --app --tailwind --no-src-dir --no-react-compiler --cache-components --use-pnpm --no-agents-md --disable-git --skip-install --yes --no-agent-feedback` |
| Exit, prompts | 0, none |
| Files | `.gitignore`, `README.md`, `app/` (`layout.tsx`, `page.tsx`, `globals.css`, `favicon.ico`), `eslint.config.mjs`, `next-env.d.ts`, `next.config.ts`, `package.json`, `pnpm-workspace.yaml`, `public/` (five SVGs), `tsconfig.json` |
| Overlap with our layer | `README.md`. It has a `.gitignore`, which ignores `.env*` |
| Installs | No |
| Offline | Works with a warm npm cache. With an empty cache, exit 1 |
| Name | Writes into `./<name>`, same package name. Capital letters are rejected (exit 1) |
| Node 22.17.1 | Generates, with no warning |

`package.json` gets `"packageManager": "pnpm@<the version on PATH>"`: 12.30.1 in one run, 10.24.0 in another. The output therefore depends on the developer's pnpm, so the pack overwrites it after generation with its own pinned version (`npm pkg set packageManager=pnpm@12.30.1`; 10.24.0 is not used). `--import-alias '@/*'` is left out because `*` is not allowed in pack argv; the default is `@/*`, unless the developer has saved another.

### What the packs do

Plan for Task 2. `<name>` is `{name}` and must be a lower-case kebab name. Every pack drops `AGENTS.md`, `CLAUDE.md`, `README.md`, `.github/**`, `.claude/**`, `node_modules/**` and `.venv/**`.

| | FastAPI | NestJS | Next.js |
|---|---|---|---|
| Toolchain | `python-uv`, Python ≥3.11 | `node-pnpm`, Node floor above | `node-pnpm`, Node floor above |
| `create.run` | `env UV_NO_SYNC=1` then the command above | the command above | the command above |
| `create.after` | `uv add --dev --no-sync pytest==9.2.0 ruff==0.17.8 mypy==2.5.0 httpx==0.29.0` | `pnpm install --lockfile-only` | `pnpm add -D vitest@5.1.2 --lockfile-only` |
| Extra `drop` | `__pycache__/**` | `dist/**` | `.next/**` |
| install | `uv sync` | `pnpm install` | `pnpm install` |
| dev | `uv run fastapi dev` | `pnpm run start:dev` | `pnpm run dev` |
| build | none (no build system) | `pnpm run build` | `pnpm run build` |
| test | `uv run pytest` | `pnpm run test` (e2e: `pnpm run test:e2e`) | `pnpm exec vitest run` |
| lint | `uv run ruff check --extend-exclude .claude` | `pnpm run lint` | `pnpm run lint` |
| format | `uv run ruff format --extend-exclude .claude` | `pnpm run format` (writes) | none (no formatter) |
| typecheck | `uv run mypy .` | `pnpm exec tsc --noEmit -p tsconfig.json` | see below |
| Health | `/health`, port 8000 | `/health`, port 3000 | `/api/health`, port 3000 |
| Pack files that replace the generator's | `main.py` | `src/app.controller.ts`, `src/app.service.ts`, `src/app.controller.spec.ts`, `test/app.e2e-spec.ts` | `next.config.ts` (content below) |
| New pack files | `tests/test_health.py`, an empty `conftest.py`, `.gitignore` | `.gitignore` | `app/api/health/route.ts`, `tests/health.test.ts` |

Checked in the scratch output, with the health files above written by hand:
- **FastAPI.** `pytest`, `ruff check`, `ruff format --check`, `mypy` passed. `fastapi dev --port 8765` answered `/health` with 200. Port 8000 was taken on this machine, so the default port comes from the generator's message.
  - Without `conftest.py`, pytest fails with `No module named 'main'`.
  - With our `.claude/` folder present, `ruff format` would rewrite `block-secrets.py`, hence `--extend-exclude` (`--exclude` would replace ruff's defaults and scan `.venv`).
  - `uv add --no-sync` and `uv lock` change only `pyproject.toml` and `uv.lock`. The lower bounds and the lock are resolved on the day of the run, so pin the tools.
- **NestJS.** Unit test, e2e test, build, lint, prettier check and `tsc` passed. `start:dev` and `node dist/main` answered `/health` on the port given in `PORT`. The default, 3000, comes from `main.ts`.
- **Next.js.** Vitest, lint and build passed with no Vitest config. `next start` and `next dev` answered `/api/health` with 200 on a port given with `-p`. The default, 3000, comes from the generated README. With `output: "standalone"` the build wrote `.next/standalone/server.js`.
- **Next.js `next.config.ts`.** The pack file replaces the generated one, so it must carry everything below. `output`, `agentRules` and `experimental.agentUpgrade` are added. `cacheComponents`, `partialPrefetching` and `turbopack.rules` come from the generator and must stay: the rules load Tailwind, so styling breaks without them. This file passed `next build`:

  ```ts
  import type { NextConfig } from "next";

  const nextConfig: NextConfig = {
    output: "standalone",
    agentRules: false,
    experimental: { agentUpgrade: false },
    cacheComponents: true,
    partialPrefetching: true,
    turbopack: {
      rules: {
        "*.css": {
          loaders: ["@tailwindcss/turbopack"],
          as: "*.css",
        },
      },
    },
  };

  export default nextConfig;
  ```
- `pnpm add --lockfile-only` and `pnpm install --lockfile-only` leave no `node_modules`. Both report peer warnings (`eslint`, `@types/node`, `chokidar`) that did not break any command.
- `tsc --noEmit` on a fresh Next checkout fails (`Cannot find name 'LayoutProps'`) until `next typegen` or a build has run. One argv cannot do both. Either leave `typecheck` unset, because `next build` checks types, or add a pack script `scripts/typecheck.sh` that runs both.
- Our layer writes no `.gitignore` inside a repo, only the workspace one. The FastAPI and NestJS packs must ship it; Next.js keeps the generator's.

### CI and Docker pins (2026-12-25)

| Pin | Value | Source |
|---|---|---|
| `astral-sh/setup-uv` | `36300bab3f61b84e19f32b6bd26b7897f3c7e951` (v10.4.2). It has no major tag after v7 | GitHub API, `repos/astral-sh/setup-uv/git/ref/tags/v10.4.2` |
| `pnpm/action-setup` | `v6`. Fails when `version` and `packageManager` differ | GitHub API, releases and `src/install-pnpm/run.ts` |
| `actions/setup-node` | `v7`, Node `22.22.3` (the floor) | GitHub API, releases |
| pnpm for both Node packs | `12.30.1`, the version of the runs above; written to `packageManager` and installed by CI | |
| uv image | `ghcr.io/astral-sh/uv:0.14` | GitHub API, latest uv release 0.14.0 |

The three pack Dockerfiles were built with Docker 29.8.0 over the scratch projects above, with the pack files copied in. Each container turned healthy and ran as a non-root user. The CI workflows were checked with actionlint only; none ran on GitHub.

## Not verified
- None of the generators states a licence for the code it writes. The usual practice is that the person who generates it owns it, but no source says so. The full-stack FastAPI template is a copy of a repo, so its MIT notice would have to be kept; it is not used here.
- The Django, Rails, Spring Boot CLI and Vite generators were not run. Their file trees come from the template sources.
- Batch 1, Node: only generation was tried on 22.17.1 (with pnpm 10.24.0). Install, build, test, lint and the health checks ran on Node 26.15.0 only. The floor, 22.22.3 or 24.15, was never run.
- Batch 1: the runs also did not cover pnpm older than 10.24, Linux or Windows hosts, or the offline behaviour of the `after` steps.
- Rails: the `rails _8.1.4.1_ new` pinning syntax, and what `--api` generates for tests.
- Spring Boot CLI: its version and maintenance status.
- Where Nest fetches its agent skills from.
- The minimum supported Rust version for Axum 0.8.9.
- golangci-lint's recommended install method.

## Recommendation

**Our own `stack-packs/<stack>/pack.yaml`, plus template files rendered by `render.py`.** It meets every need without adding a dependency, and only the ideas of Copier (trust gate, argv commands), Taskfile (named commands) and Railpack (toolchain plus start command) are borrowed. The proposed fields:

- `id`, and `matches` (the D2 or C2 option text it serves).
- `toolchain`: name, version floor, and the command that checks it.
- `create`: one of three kinds:
  - `generator`: argv lists with the pinned version and the no-prompt, no-install and no-overlap flags;
  - `template`: Go and Rust;
  - `none`.
- `commands`: install, dev, build, test, lint, format, typecheck and migrate, each as argv. These fill `commands.sh`, `lefthook.yml`, the CI steps, Makefile targets and the settings allowlist even when the generator is not run.
- `health`: path and port.
- `files/`: the Dockerfile, the health route and first test where the generator has none, and `conventions.md`.

How bootstrap uses it:
- Bootstrap shows the exact generator commands and asks once before running any of them (the trust gate).
- If the toolchain is missing, or the person says no, the repo still gets the commands and the "start by hand" note.
- Our layer wins over the generator's: the pack passes the flags that turn off overlapping files.
- Each pack gets a CI smoke test that generates, installs, runs the first test and hits the health route. It runs on a schedule and when the pack changes, because it needs the network.

**Build order:** three PRs, each with smoke tests.
1. FastAPI, NestJS, Next.js: one Python backend, one TypeScript backend, one web app. This also covers the clinic test project.
2. Django, Rails, Spring Boot, React with Vite.
3. The Go and Rust starter templates.

**Runner-up: a Copier template per stack.** It lost on four counts:
- it adds a dependency and a second template engine (Jinja2) beside `render.py`;
- running a third-party generator from Copier needs `_tasks` with `--trust`, which is the same gate with more machinery;
- its answers file would duplicate `project-profile.yaml`;
- other agents would need Copier installed too.

## Sandbox write-deny for guarded files (2026-12-25, PR #20 review)

Ask rules on `Edit` do not bind sandboxed Bash commands: only `Edit` allow and deny rules are merged into the sandbox. Sources, fetched 2026-12-25:

- [Settings reference, `sandbox.filesystem.denyWrite`](https://code.claude.com/docs/en/settings-reference#sandbox-filesystem-denywrite): an array of paths sandboxed commands cannot write; `./` is relative to the project root in project settings; on Linux and WSL2 the only wildcard that works in write lists is a trailing `/**`.
- [Permissions, match by input parameter](https://code.claude.com/docs/en/permissions#match-by-input-parameter) and [`sandbox.allowUnsandboxedCommands`](https://code.claude.com/docs/en/settings-reference#sandbox-allowunsandboxedcommands): an ask rule `Bash(dangerouslyDisableSandbox:true)` prompts before a retry outside the sandbox, also in auto mode.

So the J1 "Auto mode in sandbox" answer gets `denyWrite` entries with each file name spelled out (no wildcard except `**/`, which works on macOS only) and that ask rule. A `permissions.deny` rule was rejected: it would block the edit even after a person agrees. Not checked: how Linux treats a `denyWrite` path that does not exist yet.
