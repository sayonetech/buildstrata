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
- **Prettier config (#26).** Prettier 3.10.3, run on a file under a folder with its own `.prettierrc` and `.editorconfig`: with no flags it used both nested files. With `--config .prettierrc --no-editorconfig` it used only the root config. The CLI passes `--config` to `resolveConfig` ([get-options-for-file.js](https://github.com/prettier/prettier/blob/main/src/cli/options/get-options-for-file.js), seen 2026-12-25). So the NestJS `format` command passes both flags.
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

Batch 2 pins, from the GitHub API and the Docker Hub API (seen 2026-12-25):

| Pin | Value | Source |
|---|---|---|
| `ruby/setup-ruby` | `d04e0ade5751d863a3a446549819cebffb0a6973` (v1.349.0, 2026-12-08). `v1` is not a tag | `repos/ruby/setup-ruby/git/ref/tags/v1.349.0` |
| `actions/setup-java` | `d1374f8ac74474200d16ef8ecee22c7ae7a51880` (v6.3.0, 2026-11-14; tag `v6` is the same commit), `distribution: temurin`, `java-version: "25"` | `repos/actions/setup-java/git/ref/tags/v6.3.0` |
| Django image | `python:3.12-slim`, uv from `ghcr.io/astral-sh/uv:0.14` (the FastAPI pack uses `python:3.13-slim`) | Docker Hub |
| Rails image | `ruby:3.3-slim` | Docker Hub |
| Spring Boot images | build `eclipse-temurin:25-jdk`, run `eclipse-temurin:25-jre` | Docker Hub |
| React + Vite images | build with Node (`node:22-slim` and `node:24-slim` exist), serve `dist/` with `nginx:1.30-alpine` (stable is 1.30.9) | Docker Hub, [nginx downloads](https://nginx.org/en/download.html) |
| PostgreSQL for the Rails smoke test and CI | `postgres:18-alpine` | Docker Hub |

The batch 2 images were not built locally (no Docker daemon); the tags above were only checked to exist.

Batch 3 pins (seen 2026-12-25):

| Pin | Value | Source |
|---|---|---|
| `actions/setup-go` | `d8cbb8045d7f43706b9177cceb36c1f91a6644d5` (v7.1.0, 2026-11-17; tag `v7` is the same commit) | GitHub API, `repos/actions/setup-go/commits/v7.1.0` |
| `golangci/golangci-lint-action` | `7ea8a6a1a5d2fe712d3dd4b2c555144a110eb5b6` (v10.0.0, 2026-12-19). The tag is annotated: this is the commit it points to. There is no `v10` tag | GitHub API, `repos/golangci/golangci-lint-action/commits/v10.0.0` |
| Go, golangci-lint | `1.27.5`, `v2.16.0` (2026-12-09) | [go.dev/dl](https://go.dev/dl/?mode=json), GitHub API, releases |
| Rust | `1.100.1`, not 1.101.0: see the runs below | [official-images `library/rust`](https://github.com/docker-library/official-images/blob/master/library/rust) |
| Go images | build `golang:1.27.5-alpine`, run `gcr.io/distroless/static-debian13:nonroot` | Docker Hub, `docker buildx imagetools inspect` |
| Rust images | build `rust:1.100.1-slim`, run `gcr.io/distroless/cc-debian13:nonroot` | the same |

All four images have `linux/amd64` and `linux/arm64` manifests.

## Runs on 2026-12-25 (batch 2)

Each pinned command ran in a scratch folder outside the repo, with no TTY. macOS (arm64), uv 0.8.19, Node 26.15.0, pnpm 12.30.1, Ruby 4.0.5 (Homebrew; the system Ruby 2.6 is below the Rails floor), RubyGems 4.0.11, PostgreSQL 14, Temurin JDK 25.0.5.1 unpacked into the scratch folder. The Docker daemon was not running, so nothing ran in a container and no image was built.

### Versions chosen

| Package | Version (released) | Why |
|---|---|---|
| Django | 6.1.4 (2026-12-02) | plan pin |
| gunicorn | 27.0.1 (2026-11-12) | latest |
| pytest, ruff, mypy | 9.2.0 (2026-10-27), 0.17.8 (2026-12-17), 2.5.0 (2026-12-16) | same pins as the FastAPI pack |
| pytest-django | 4.14.0 (2026-08-10) | latest. Its classifiers stop at Django 6.0; the test passed on 6.1.4 |
| django-stubs | 6.1.3 (2026-12-05) | latest, lists Django 6.1. Its `compatible-mypy` extra says `mypy<2.5`; without the extra it installs and ran with mypy 2.5.0 |
| Rails | 8.1.4.1 (2026-11-04) | plan pin, `required_ruby_version >= 3.2.0` |
| Spring Boot | 4.2.1 | plan pin, the Initializr default ([metadata](https://start.spring.io/metadata/client), seen 2026-12-25). Its wrapper fetches Maven 3.10.2 |
| create-vite, Vite, Vitest | 9.4.2 (2026-12-21), 8.4.6 (2026-12-24), 5.1.2 (2026-11-25) | plan pins; Vite is what the template's `^8.4.5` resolved to |
| jsdom | 31.3.0 (2026-12-13) | latest. `engines` `^22.22.2 \|\| ^24.15.0 \|\| >=26.0.0` fits our Node floor |
| @testing-library/react, @testing-library/dom | 16.3.3 (2026-08-27), 10.4.2 (2026-09-13) | latest. `dom` is a peer dependency of `react`, so it is added by name |

Sources: PyPI JSON, the npm registry and the RubyGems API, seen 2026-12-25.

### Django

| Point | Result |
|---|---|
| Command | `uvx --from django==6.1.4 django-admin startproject config .`, in the project folder |
| Exit, prompts | 0, none |
| Name | `startproject slotwise-api` fails: not a valid identifier. With `config .` the folder name does not matter |
| Files | `manage.py`, `config/{__init__,asgi,settings,urls,wsgi}.py`; after the `uv` steps, `pyproject.toml` and `uv.lock` |
| Overlap with our layer | None. No `.gitignore`, no README, no test |
| `uv sync`, `manage.py check` | pass |
| `runserver 127.0.0.1:8000` | `/` answered 200 (the welcome page). Once `health/` is in `urls.py`, `/` answers 404 |

- **`uv init --bare` takes the Python of the machine.** Here it wrote `requires-python = ">=3.14"`, which no 3.12 image can install. `uv init --bare --python 3.12` writes `>=3.12`; sync, check, test and mypy then passed on Python 3.12.11.
- **The generated files are not ruff-formatted** (single quotes): `ruff format --check` fails on 5 of them. `uvx ruff@0.17.8 format --no-cache` in the project folder rewrites them without installing anything into it (without `--no-cache` it leaves `.ruff_cache/`).
- **mypy fails on the generated settings**: `config/settings.py: Need type annotation for "ALLOWED_HOSTS"`, with or without the django-stubs plugin. This `mypy.ini` passed:

  ```ini
  [mypy]
  plugins = mypy_django_plugin.main

  [mypy.plugins.django-stubs]
  django_settings_module = config.settings

  [mypy-config.settings]
  disable_error_code = var-annotated
  ```
  Corrected on 2026-12-25 (PR review): the shipped `config/settings.py` gives `ALLOWED_HOSTS` its values, so mypy 2.5.0 passes on a generated project without the `[mypy-config.settings]` override, and the shipped `mypy.ini` omits it. The override was for the generator's own settings.
- **pytest needs `pytest.ini`** with `DJANGO_SETTINGS_MODULE = config.settings` (also used: `pythonpath = .`, `testpaths = tests`). Without it the test fails with `ImproperlyConfigured`.
- With a `health` view returning `{"status": "ok"}` and `tests/test_health.py` using `django.test.Client`: pytest, `ruff check`, `ruff format --check`, mypy and `uv lock --locked` passed. `gunicorn config.wsgi:application` answered `/health/` with 200; `/health` without the slash gave 301.
- The settings have `DEBUG = True`, `ALLOWED_HOSTS = []`, a literal `django-insecure-` `SECRET_KEY` and SQLite. They are development settings, not production ones.

### Rails

| Point | Result |
|---|---|
| Install | `gem install --install-dir .gemhome --no-document --version=8.1.4.1 rails` (66 gems) |
| Command | `env GEM_HOME=.gemhome GEM_PATH=.gemhome .gemhome/bin/rails _8.1.4.1_ new <name> --api -d postgresql --skip-ci --skip-docker --skip-kamal --skip-solid --skip-git --skip-bundle --no-rc` |
| Exit, prompts | 0, none. Nothing lands in the person's gems; `.gemhome` stays beside the project, not in it |
| Name | `slotwise-api` keeps its folder; the module is `SlotwiseApi`, the databases `slotwise_api_*` |
| Files | `Gemfile`, `Rakefile`, `README.md`, `config.ru`, `.ruby-version`, `.rubocop.yml`; `app/` (controller, job, mailer, record, mailer layouts); `bin/` (`brakeman`, `bundler-audit`, `ci`, `dev`, `rails`, `rake`, `rubocop`, `setup`, `thrust`); `config/` (`application`, `boot`, `cable`, `ci`, `database`, `environment`, `environments/*`, `initializers/{cors,filter_parameter_logging,inflections}`, `locales/en.yml`, `puma`, `routes`, `storage`, `bundler-audit`, **`credentials.yml.enc`, `master.key`**); `db/seeds.rb`; `public/robots.txt`; `test/test_helper.rb` and `.keep` files; `lib/`, `log/`, `script/`, `storage/`, `tmp/`, `vendor/` |
| Test generated | None, only `test_helper.rb` (0 runs) |
| `/up` | In `config/routes.rb`. Default port 3000 (`ENV PORT`), `-p` works |
| `bundle lock` | Exit 0, writes `Gemfile.lock` with Linux and macOS platforms, installs nothing |
| `bin/rubocop` | No offences, also with our health test |
| `bin/rails zeitwerk:check` | Passes, with no database |

- **`master.key` is written even with `--skip-git`, and `--skip-git` also drops `.gitignore`**, so a commit would take the key with it. There is no flag to skip credentials. The pack must drop `config/master.key` and `config/credentials.yml.enc` and ship its own `.gitignore`. Without both files, rubocop, the tests and the development server still passed. Production then needs `SECRET_KEY_BASE`: without it the server stops with `Missing secret_key_base`.
- The generator's `.gitignore` (without `--skip-git`) ignores `/.bundle`, `/.env*`, `/log/*`, `/tmp/*`, `/storage/*` (keeping their `.keep` files) and `/config/*.key`.
- **`--skip-solid`** (added 2026-12-25 after the final review; `rails new --help` of 8.1.4.1: "Skip Solid Cache, Queue, and Cable setup", and [the generator options](https://github.com/rails/rails/blob/v8.1.4.1/railties/lib/rails/generators/app_base.rb), seen 2026-12-25). Without it, `--skip-bundle` means the Solid install tasks never run: `solid_cache`, `solid_queue` and `solid_cable` stay in the `Gemfile` and `config/database.yml` lists `cache`, `queue` and `cable` production databases that have no schema files. With it, compared by generating both ways: those three gems are gone, production has one database, `config/puma.rb` has no Solid Queue plugin, and the `Gemfile` gets a commented-out `gem "redis"`. `config/cable.yml` names the `redis` adapter in production either way. The locked-gem counts and names in this section come from the run without the flag.
- **`--no-rc`** stops `rails new` reading the person's `~/.railsrc`. The tree is the same with it.
- **`gem exec --version=8.1.4.1 rails new …` also works, but not for us.** On RubyGems 4.0.11 it installs into the default gem folder (`Gem.dir`), and with a relative `GEM_HOME` it crashed (`undefined method 'name' for nil`).
- `--skip-ci` leaves `bin/ci` and `config/ci.rb` (a local script, not a workflow). `--skip-rubocop`, `--skip-brakeman` and `--skip-bundler-audit` exist; our lint command needs RuboCop.
- **Tests need a database that exists.** With nothing listening, `bin/rails test` fails with `DatabaseConnectionError` as soon as there is one test; with a server but no database, `NoDatabaseError`. It passed with `DATABASE_URL=postgres://postgres:postgres@127.0.0.1:<port>/<existing database>`, or after `RAILS_ENV=test bin/rails db:create`. `bin/rails db:prepare` alone, with a `DATABASE_URL` that names no database, creates only the development one.
- **The development server's `/up` answers 500 without its database** (`NoDatabaseError`), and 200 after `bin/rails db:prepare`, or with a `DATABASE_URL` that names an existing database. In production mode it answered 200 with no database, given `SECRET_KEY_BASE`, also over plain HTTP.
- **The Ruby floor must be 3.3, not 3.2.** The lock resolved here holds `net-imap` 0.7.0, `parallel` 2.3.0, `rbs` 4.4.0 and `solid_cable` 4.1.0, which all need Ruby ≥3.3 (all 98 locked gems checked against the RubyGems API; none needs more). Ruby 3.2 reached end of life on 2026-04-01 ([branches](https://www.ruby-lang.org/en/downloads/branches/)). A lock made on a newer Ruby could later ask for more than 3.3.
- `.ruby-version` holds the generating Ruby (`ruby-4.0.5` here), so it differs from machine to machine.

### Spring Boot

| Point | Result |
|---|---|
| Command | `curl -fsSL -G https://start.spring.io/starter.zip -d type=maven-project -d bootVersion=4.2.1 -d javaVersion=25 -d dependencies=web,actuator -d groupId=com.example -d artifactId=app -d packageName=com.example.app -o starter.zip`, then `unzip -q starter.zip` |
| Java | The metadata accepts 17 (default), 21, 25 and 27 ([metadata](https://start.spring.io/metadata/client), seen 2026-12-25). 25 is the newest LTS |
| Files | `pom.xml`, `mvnw`, `mvnw.cmd`, `.mvn/wrapper/maven-wrapper.properties`, `.gitignore`, `.gitattributes`, `HELP.md`, `src/main/java/com/example/app/AppApplication.java`, `src/main/resources/application.properties`, `src/test/java/com/example/app/AppApplicationTests.java`, plus `starter.zip`. `mvnw` stays executable |
| Overlap with our layer | None. It has its own `.gitignore` (`target/`, IDE files; no `.env`) |
| `./mvnw -B test` | 1 test, pass |
| `./mvnw -B -q -DskipTests package` | pass, `target/app-0.0.1-SNAPSHOT.jar` |
| Compile with `-Dmaven.compiler.failOnWarning=true` | pass |
| `SERVER_PORT=8081 ./mvnw spring-boot:run` | `/actuator/health` 200, `"status":"UP"`. `/` is 404 |

- **The lint command needs `clean`.** After a plain compile, `compile -Dmaven.compiler.failOnWarning=true` skips the up-to-date classes and passes even with a warning in them. `./mvnw -B -q -DskipTests clean compile -Dmaven.compiler.failOnWarning=true` failed, as it should, on a warning added for the check.
- `./mvnw -B -q dependency:go-offline` passed.
- **The floor is Java 25.** With `javaVersion=25`, JDK 21 fails: `release version 25 not supported`.
- **An unknown `bootVersion` is not rejected.** `9.9.9`, `5.0.0` and `4.2.9` all returned 200 and a zip whose `pom.xml` names that parent version, so the failure only shows at the first Maven run. Below the supported range (`3.5.0`: `compatibility range is >=4.0.0`) or malformed, it returns 400 and `curl -f` fails.

### React + Vite

| Point | Result |
|---|---|
| Command | `npx --yes create-vite@9.4.2 <name> --template react-ts --no-interactive --no-immediate` |
| Exit, prompts | 0, none. Installs nothing |
| Files | `.gitignore`, `.oxlintrc.json`, `README.md`, `index.html`, `package.json`, `public/{favicon,icons}.svg`, `src/{App.tsx,App.css,main.tsx,index.css}`, `src/assets/{hero.png,react.svg,vite.svg}`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json`, `vite.config.ts` |
| Overlap with our layer | `README.md`. Its `.gitignore` does not ignore `.env` (only `*.local`) |
| `npm pkg set`, `pnpm add -D … --lockfile-only` | pass, `pnpm-lock.yaml`, no `node_modules` |
| `pnpm run lint` (oxlint), `pnpm run build` (`tsc -b && vite build`) | pass; output in `dist/`. A type error fails the build |
| `pnpm run dev --port 5174` | `http://localhost:5174/` 200. **`127.0.0.1` is refused**: on this machine Vite listens on `[::1]` only |

- Test setup that renders `App`: `src/App.test.tsx` (`render(<App />)`, then `getByRole('heading', { name: 'Get started' })`) with this `vitest.config.ts`. Without a config the test fails (no DOM).

  ```ts
  import react from '@vitejs/plugin-react'
  import { defineConfig } from 'vitest/config'

  export default defineConfig({
    plugins: [react()],
    test: { environment: 'jsdom' },
  })
  ```
- Lint and build still passed with the test file in `src/`. Test, lint and build also passed on Node 22.22.3, the floor, with pnpm 12.30.1.
- `tests/stackpacks/smoke.py` asks `127.0.0.1`, so for this pack the dev server needs `--host 127.0.0.1`; `pnpm run dev --host 127.0.0.1 --port 5175` answered there with 200.

### Differences from the plan

- **Rails run**: two `create.run` steps (`gem install --install-dir`, then the installed binstub) instead of `gem exec`; add `--no-rc`; floor `3.3`; drop `config/master.key` and `config/credentials.yml.enc`; ship a `.gitignore`.
- **Django**: `uv init --bare --python 3.12`; format the generated code in `create.after` (`uvx ruff@0.17.8 format --no-cache`); `mypy.ini` needs no override with the shipped settings (see the correction above).
- **Spring Boot**: lint is `clean compile`; an unknown `bootVersion` returns 200; the pack ships its own `.gitignore` (written before the generator runs, so it replaces the generator's). The generator's does not ignore `.env`: the pack's must hold `.env`, `.env.*` and `!.env.example`, and carry over `target/`, the other generated entries (`HELP.md`, `.mvn/wrapper/maven-wrapper.jar`) and the IDE lines.
- **React + Vite**: add `@testing-library/dom@10.4.2`; bind `127.0.0.1` for the smoke test. The pack also ships its own `.gitignore`, which the plan's file list lacks: the generator's does not ignore `.env`. It replaces the generator's, so it must hold `.env`, `.env.*` and `!.env.example`, and carry over `node_modules`, `dist`, `dist-ssr`, `*.local`, the log lines and the editor and IDE lines.

### PR review changes (2026-12-25)

**Rails: the lock can need a newer Ruby than CI and Docker.** Bundler resolves for the Ruby that runs it: `metadata_dependencies` uses `Bundler::RubyVersion.system` ([definition.rb at 4.0.11](https://github.com/ruby/rubygems/blob/v4.0.11/bundler/lib/bundler/definition.rb), seen 2026-12-25), and `bundle lock --help` of 4.0.11 (seen 2026-12-25) has no option for a target Ruby. A `ruby` line in the `Gemfile` does not steer it either: on Ruby 4.0.5, a `Gemfile` with `ruby "3.1.0"` and `gem "net-imap", "0.7.0"` (needs ≥3.3) locked with exit 0 and recorded `ruby 4.0.5`.

Decision: detect it. The pack ships `test/gems_ruby_test.rb`, which fails when an installed gem's [`required_ruby_version`](https://guides.rubygems.org/specification-reference/#required_ruby_version) (seen 2026-12-25) does not allow the Ruby of CI and Docker. It works offline after `bundle install`, runs with `bin/rails test`, and also catches a later `bundle add` or `bundle update`. It passed on a generated project on Ruby 4.0.5, and failed once a path gem needing ≥3.4 was added.
- Not chosen: resolving in a `ruby:3.3` container needs Docker on every generating machine; CI and Docker following the generator's Ruby would give each person a different CI, written before the generator runs; overriding Bundler's private methods would break on an upgrade.
- Cost: the lock is not fixed for the person; on a newer Ruby they may have to run `bundle update <gem>` on 3.3. The check reads the gems of the platform it runs on.

**Django: debug is off unless asked.** `config/settings.py` defaults `DJANGO_DEBUG` to `false`. `config/settings_dev.py` turns it on and is named by `pytest.ini`, `mypy.ini` and the `dev` and `migrate` commands. A `conftest.py` that set the variable did not work: pytest-django 4.14.0 imported the settings first.

**react-vite:** nginx listens on IPv4 only, because a `listen [::]` line stops it on a host without IPv6.

**Spring Boot download:** `curl` now has `--proto =https --tlsv1.2` ([curl man page](https://curl.se/docs/manpage.html#--proto), seen 2026-12-25; protocols denied by `--proto` stay denied on redirects). The zip cannot be checked for integrity: start.spring.io builds it per request and publishes no checksum for it, so TLS to the server is the only protection.

**All packs:** `.dockerignore` now also lists `**/*.pem` and `**/*.key`. Nothing the images need matched in generated projects. A public certificate that an app must ship (a database CA bundle, say) needs a `!` line.

### What batch 2 has not run

- No Dockerfile was drafted into an image: the four are **not built locally**.
- Nothing ran on Linux or in CI. Rails was not run on Ruby 3.3 or on PostgreSQL 18, only on Ruby 4.0.5 and PostgreSQL 14.
- The offline behaviour of the four generators was not tried.

## Runs on 2026-12-25 (batch 3)

Hand-written Go and Rust starters, built in a scratch folder outside the repo. macOS (arm64), Go 1.27.5 (downloaded by `GOTOOLCHAIN=auto` from 1.26.4), golangci-lint 2.16.0 (release archive, checksum verified), Docker 29.8.0. Rust is not installed on the host: every Cargo command ran in `rust:1.100.1-slim`.

### Go

| Point | Result |
|---|---|
| Files | `go.mod` (`module app`, `go 1.27.5`), `main.go`, `main_test.go`, `.golangci.yml` (`version: "2"`). Standard library only, so no `go.sum` |
| `go test ./...`, `go vet ./...`, `gofmt -l .` | pass |
| `golangci-lint run` | `0 issues.` (the 2.16.0 binary is built with Go 1.27.4; it accepted `go 1.27.5`) |
| `PORT=8081 go run .` | `/health` 200, `{"status":"ok"}` |
| `go run . healthcheck` | exit 0 with the server up, exit 1 with it down |
| SIGTERM | exit 0 |

**golangci-lint install.** The project recommends the release binary, through `install.sh` with a version: `curl -sSfL https://golangci-lint.run/install.sh | sh -s -- -b $(go env GOPATH)/bin v2.16.0`. It says `go install` and `go tool` are not guaranteed to work ([local installation](https://golangci-lint.run/docs/welcome/install/local/), updated 2026-12-22, seen 2026-12-25).

**`install-only`.** `golangci-lint-action` v10.0.0 has the input. It installs, adds the binary to `PATH` and returns before linting ([action.yml](https://github.com/golangci/golangci-lint-action/blob/v10.0.0/action.yml), [src/run.ts](https://github.com/golangci/golangci-lint-action/blob/v10.0.0/src/run.ts), seen 2026-12-25). Pass `version: v2.16.0` with it. Read in the source; not run on GitHub.

`actions/setup-go` v7 keys its module cache on `go.mod` by default, so `cache: true` works with no `go.sum` ([README](https://github.com/actions/setup-go/blob/v7.1.0/README.md), seen 2026-12-25).

### Rust

**The pin is 1.100.1, not 1.101.0.** Rust 1.101.0 was released on 2026-12-24 ([release](https://github.com/rust-lang/rust/releases/tag/1.101.0)), and Docker Hub had no official `rust:1.101.0` image the next day: the newest tag in [official-images](https://github.com/docker-library/official-images/blob/master/library/rust) was 1.100.1 (seen 2026-12-25). `rust-toolchain.toml`, CI, `rust-version` and the Dockerfile must name one version, so it is 1.100.1. It is also the Rust on the `ubuntu-latest` image ([Ubuntu 26.04 readme](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md), seen 2026-12-25).

| Point | Result |
|---|---|
| Files | `Cargo.toml` (package `app`, edition 2024, `rust-version = "1.100.1"`), `Cargo.lock`, `rust-toolchain.toml` (`channel = "1.100.1"`, `clippy` and `rustfmt`), `src/main.rs` |
| Direct dependencies | axum `=0.8.9` (default features); tokio `=1.55.0` with `io-util`, `macros`, `net`, `rt-multi-thread`, `signal`, `time` |
| Dev dependencies | tower `=0.5.3` (`util`), http-body-util `=0.1.5`, both the latest on crates.io ([tower](https://crates.io/api/v1/crates/tower), [http-body-util](https://crates.io/api/v1/crates/http-body-util), seen 2026-12-25) |
| `cargo generate-lockfile` | 53 packages besides `app`. One held back: `matchit` 0.8.4 (axum asks for exactly that) |
| Highest MSRV | **1.85** (tokio 1.55.0, hyper-util 0.1.22, windows-link 0.101.0). axum declares 1.80 |
| `cargo test --locked` | 3 tests pass |
| `cargo clippy --all-targets --locked -- -D warnings`, `cargo fmt --check`, `cargo check --all-targets --locked` | pass |
| `PORT=3001 cargo run` | `/health` 200, `{"status":"ok"}`; `app healthcheck` exit 0 up, 1 down |

**rustup and `rust-toolchain.toml`.** Auto-installation is on by default (`RUSTUP_AUTO_INSTALL`, [environment variables](https://rust-lang.github.io/rustup/environment-variables.html), seen 2026-12-25; restored in rustup 1.28.1, 2025-03-05, [changelog](https://github.com/rust-lang/rustup/blob/main/CHANGELOG.md), seen 2026-12-25). `ubuntu-latest` is Ubuntu 26.04 with rustup 1.29.3 ([runner image](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md), seen 2026-12-25), so a first `cargo` command installs the pinned channel by itself.
- Tried in `rust:1.100.1-slim` (rustup 1.29.4) with `channel = "1.101.0"`: `cargo clippy` installed the toolchain with `clippy` and `rustfmt`, then passed.
- rustup 1.30 stops auto-installing for most `rustup` subcommands, not for the `cargo` proxy ([issue 4836](https://github.com/rust-lang/rustup/issues/4836#issuecomment-4467247352), seen 2026-12-25).
- CI should still run `rustup toolchain install` (no argument) first: it installed the channel and both components from the file, is a visible step, and does not depend on the setting. Not run on GitHub.

### Docker

Both images built, ran as user 65532 and turned healthy through `HEALTHCHECK CMD ["/app", "healthcheck"]` (first check after the default 30 s). Go: 15.1 MB. Rust: 56.6 MB. Built for arm64 only.

| `docker stop` | Go | Rust |
|---|---|---|
| Idle server | under 1 s, exit 0 | under 1 s, exit 0 |
| With a half-sent request open, `-t 10` | 4.9 s, exit 0 (`ReadHeaderTimeout` 5 s) | without a limit: killed at 10 s, exit 137. With an 8 s limit: 8.2 s, exit 1 |

- **The Rust starter needs its own shutdown limit.** `with_graceful_shutdown` waits for open connections with no end. After the signal the starter now exits with code 1 after 8 s.
- **On this machine `docker stop` without `-t` kills after about 3 s**, also for a plain `sleep` container. The documented default is 10 s ([docker stop](https://docs.docker.com/reference/cli/docker/container/stop/), seen 2026-12-25). A smoke test should pass `-t 10`.

### Differences from the plan (batch 3)

- Rust is `1.100.1`, not `1.101.0` (no official image yet). Raise it when `rust:<version>-slim` exists.
- `src/main.rs` adds the 8 s shutdown limit.
- The smoke test's `docker stop` should pass `-t 10`.

## Not verified
- None of the generators states a licence for the code it writes. The usual practice is that the person who generates it owns it, but no source says so. The full-stack FastAPI template is a copy of a repo, so its MIT notice would have to be kept; it is not used here.
- The Spring Boot CLI generator was not run; the pack downloads from start.spring.io instead.
- Batch 1, Node: only generation was tried on 22.17.1 (with pnpm 10.24.0). Install, build, test, lint and the health checks ran on Node 26.15.0 only. The floor, 22.22.3 or 24.15, was never run.
- Batch 1: the runs also did not cover pnpm older than 10.24, Linux or Windows hosts, or the offline behaviour of the `after` steps.
- Spring Boot CLI: its version and maintenance status.
- Where Nest fetches its agent skills from.
- Batch 3: nothing ran in CI or on an amd64 host, and the Go starter was not run outside Docker on Linux.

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
