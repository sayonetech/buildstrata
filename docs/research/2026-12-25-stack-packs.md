# Stack packs: what format, how each stack starts, and in what order
Date: 2026-12-25   Needs: (1) `generate.py` can run it with no prompts; (2) every generator and framework version is pinned, so output can be reproduced; (3) nothing third-party is vendored: generators are fetched from upstream at run time; (4) the client can own the generated code; (5) every stack gets the same running base: a health check, a first test, a Dockerfile, a CI job, and the format, lint and test commands the generated hooks already read (`.claude/hooks/commands.sh`, `lefthook.yml`, `ci.yml`); (6) each pack can be smoke-tested in CI; (7) plain data any agent can read, parsed with Python plus PyYAML (already used by the bootstrap scripts); (8) a missing toolchain or no network leads to a clear "start by hand" path, never a broken repo.

Scope was already decided (requirements, 24 December): in v1 every backend in the pool (Django, FastAPI, NestJS, Rails, Spring Boot, Go, Rust), plus React with Vite and Next.js, gets the same running base. Mobile starters (Flutter, React Native) are a later build step and are out of scope here.

All sources were seen on 2026-12-25. Facts come from registry metadata (PyPI, RubyGems, npm, Maven Central, crates.io), from upstream repos and package tarballs, and from the official docs. Packages were downloaded and read but no generator was run end to end, except one Spring Initializr zip.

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
| NestJS | `npx @nestjs/cli@12.1.0 new … --skip-git --skip-install --no-interactive --no-observe --skip-skills` (2026-12-22). ESM and Vitest by default; oxlint and prettier ([first steps](https://github.com/nestjs/docs.nestjs.com/blob/master/content/first-steps.md), [usages](https://github.com/nestjs/docs.nestjs.com/blob/master/content/cli/usages.md)) | Writes `AGENTS.md` plus `.claude/skills` unless `--skip-skills`. Run without a prompt it sets up NestJS Observe unless `--no-observe`. Unit and e2e specs | Node: the package declares ≥20.11, but the docs ask for ≥22.22.3 for the generators | MIT; the generated `package.json` says `UNLICENSED` |
| React + Vite | `npm create vite@9.4.2 … -- --template react-ts --no-interactive --no-immediate` (2026-12-21; Vite 8.4.6) ([guide](https://github.com/vitejs/vite/blob/main/docs/guide/index.md)) | No test runner, no formatter; oxlint by default | Node ≥22.12 once Vitest is added (Vitest 5.1.2 engines) | MIT |
| Next.js | `npx create-next-app@16.5.3 … --ts --eslint --app --use-pnpm --disable-git --skip-install --yes --no-agent-feedback --reset-preferences` (2026-12-17) ([installation](https://github.com/vercel/next.js/blob/canary/docs/01-app/01-getting-started/01-installation.mdx)) | Writes `AGENTS.md`, which `next dev` re-adds if removed; no test runner. The documented Docker path is `output: "standalone"` ([with-docker](https://github.com/vercel/next.js/tree/canary/examples/with-docker)) | Node ≥20.9 | MIT |
| Go | No official web-service generator: `gonew` is "highly experimental" ([gonew](https://pkg.go.dev/golang.org/x/tools/cmd/gonew)). Since Go 1.22, `net/http` routing handles methods and path wildcards, so a starter needs no framework ([routing](https://go.dev/blog/routing-enhancements)). Go 1.27 ([releases](https://go.dev/doc/devel/release)) | — | Go | BSD-3-Clause |
| Rust | No generator beyond `cargo new` ([cargo new](https://doc.rust-lang.org/cargo/commands/cargo-new.html)). Axum 0.8.9 ([crates.io](https://crates.io/api/v1/crates/axum)) | — | Rust | MIT (axum) |

## Findings
- Generators now write files that belong to our layer:
  - Nest writes agent skills and `AGENTS.md`;
  - Next writes `AGENTS.md` and an agent-feedback setting;
  - Rails writes its own CI, Dockerfile and deploy config.
  - Each of these has a flag to turn it off: for Rails `--skip-ci`, `--skip-docker`, `--skip-kamal` (the generator flag list in the sources above). A pack must pass those flags, or the generated repo gets two CI workflows and two sets of agent rules.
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

## Not verified
- None of the generators states a licence for the code it writes. The usual practice is that the person who generates it owns it, but no source says so. The full-stack FastAPI template is a copy of a repo, so its MIT notice would have to be kept; it is not used here.
- No generator was run end to end. The file trees come from the template sources, except for Spring. The following are unconfirmed:
  - whether prompts stay off inside Claude Code's terminal;
  - whether `fastapi-new` and `create-next-app` work offline.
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
