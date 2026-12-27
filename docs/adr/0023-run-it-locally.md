# 0023. Running a generated repo locally: Compose, the database setting, an apps repo's root commands

Status: Proposed

Date: 2026-12-27

## Context

The group 1 run (#80) produced a repo that could not run: an `apps` repo had only `make setup`, CI jobs that always failed, Lefthook and Claude hooks that only printed a reminder, no `docker-compose.yml` although F11 asked for one, Django on SQLite although D3 was PostgreSQL, and no app created because one part's Node version was too old. Research: [docs/research/2026-12-27-run-it-locally.md](../research/2026-12-27-run-it-locally.md).

## Decision

1. **Compose** (F10 Docker Compose, or F11 with docker-compose): `docker-compose.yml` runs the services the answers need, from `data/compose-services.yaml`: the database (D3 PostgreSQL 18, MySQL 8.4, MongoDB 8.0), the cache (D5 Redis / Valkey: Valkey 9), Mailpit (F12). Images are pinned by index digest like the Dockerfiles. With F11's first option the apps run too, built from their Dockerfiles, with their `.env` (optional) and the services' names in place of `localhost`. `make services`, `make up` and `make down` run it. MinIO, LocalStack and the other F12 stand-ins stay in #55.
2. **Django reads its settings from the environment**: `DATABASE_URL` (postgres, mysql or sqlite; unset is SQLite) and `SMTP_HOST`/`SMTP_PORT` (unset prints mail). `config/settings_dev.py` reads the app's `.env`. The pack adds the driver D3 names through `create.extras`, commands that run only when the answers match.
3. **An apps repo's root**: the Makefile has one target per app and command (`backend-test`) and a repo-wide one that runs every app (`test`); `make dev` runs every dev server at once; `make setup` installs each app that exists and names the ones that do not. CI, Lefthook and the Claude hooks run those `make` targets; CI sets up every app's toolchain from one partial template.
4. **Generators**: a part whose toolchain is missing is skipped and named; the other parts of the repo still run.
5. **`make setup`'s tool check** compares versions with the floors in `.buildstrata/tools.json`.
6. **The README's "Run it locally"** lists the steps in order, from the same data.

## Options considered

- A task runner or a workflow per app for the root commands: lost to Make, which every generated repo already uses and which gives the hooks something to run.
- `dj-database-url`: a package for what the stdlib does in a few lines.
- MailHog: unmaintained. Redis: not under an open-source licence since 8.

## Consequences

- A new teammate follows one list and gets running apps, services and tests; CI checks the same things.
- `scripts/pin-base-images.py` must refresh the Compose images too.
- Packs other than Django still read their own variables; a pack that wants Compose to set something for its image adds a `compose` block.
