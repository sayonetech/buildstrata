# A seed command for local and staging data (F16)
Date: 2026-12-26   Needs: F16's default promises a seed command for local and staging, and staging with no real personal data. Generate something stack-native that a fresh repo can run on day one without failing, that points the team at where seed code goes, and that adds no dependency the starter does not use.

All facts seen 2026-12-26 unless marked. Registry facts come from the registries' JSON APIs (rubygems.org, pypi.org, registry.npmjs.org, repo1.maven.org, crates.io, proxy.golang.org) and the GitHub / GitLab APIs.

## What the starters have today (read from this repo)

| Pack | DB in the starter | ORM (D4) wired | Notes |
|---|---|---|---|
| rails | PostgreSQL (`rails new … -d postgresql`) | Active Record | `rails new` writes `db/seeds.rb` (see Rails below) |
| django | SQLite (`config/settings.py.tmpl`, `db.sqlite3`) | Django ORM | No app yet: only the `config` project package |
| fastapi | none | none (no SQLAlchemy) | `fastapi-new` starter, `main.py` |
| nestjs | none | none | Nest CLI starter |
| nextjs | none | none | |
| react-vite | none | none | Web only; F16 does not apply |
| spring-boot | none | none (`dependencies=web,actuator`, no JPA, no Flyway) | |
| go | none | none | Own `net/http` template |
| rust | none | none (Cargo.toml has axum + tokio only) | Own template |

So D3/D4 are asked but **no pack wires a database driver or ORM except rails and django**. Any seed file for the other seven has nothing to seed.

Other repo facts that matter for the recommendation:
- `skills/bootstrap/scripts/packs.py:30` `COMMANDS = ("install", "dev", "build", "test", "lint", "format", "typecheck", "migrate", "e2e")`: no `seed`. `migrate` is in COMMANDS and set by rails and django, but `templates/common/Makefile.tmpl` has **no `migrate` target** (likely a gap of its own).
- `templates/common/README.md.tmpl:154`: when F16 = "Seed command…" the README only says `TODO: the seed command for local and staging data (F16) is not generated.`
- Coverage `all` globs are broad (`**/*.py`, `**/*.go`, `src/**/*.rs`, `src/main/java/**/*.java`): a new seed file under them counts against the coverage gate unless it is added to `exclude`.

## Options

| Option | What gets generated | For | Against |
|---|---|---|---|
| **A. `make seed` + native seed where one exists, stub elsewhere** | New pack command `seed`; Makefile target; Rails uses the `db/seeds.rb` it already has; other backends get one stub file that prints "nothing to seed yet" and exits 0 | One stable entry point for people, CI and agents from day one; Rails needs zero new files; the stub says where the real seed goes once D4 is wired | Seven stubs that do nothing until models exist; each new file must be kept out of coverage; Rust/Spring need a little extra wiring (see below) |
| **B. README TODO only** (today) | Nothing but the TODO line | No dead code | No entry point; F16's "seed command" answer changes nothing in the repo; an agent adding the first model has no place to put seed data |
| **C. A + anonymiser config** | Also a Greenmask / PostgreSQL Anonymizer config | Covers the "anonymised copies only" half of F16 | No tables exist, so the config would be empty; tools cover PostgreSQL (and MySQL partly) only, not MongoDB / DynamoDB / Firestore / SQL Server (D3); it needs a production DB and a staging pipeline (F2/N) that do not exist on day one |

## Findings (per stack)

### Rails (pack: Rails 8.1.4.1)
- **Native mechanism:** `db/seeds.rb` + `bin/rails db:seed`. `db:prepare` and `db:setup` also load seeds when they create the DB; `bin/rails db:seed:replant` truncates and reloads. Source: https://guides.rubyonrails.org/active_record_migrations.html ("Migrations and Seed Data", "Preparing the Database"), seen 2026-12-26.
- **The generator already writes `db/seeds.rb`** (comment-only, with the idempotency advice). Source: https://raw.githubusercontent.com/rails/rails/main/railties/lib/rails/generators/rails/app/templates/db/seeds.rb.tt, seen 2026-12-26. Not checked: that the 8.1.4.1 tag has the same file and that `--api` keeps it (the generator only skips `db/` with `--skip-active-record`).
- **Idempotency (official):** "The code here should be idempotent so that it can be executed at any point in every environment", example `MovieGenre.find_or_create_by!(name: genre_name)`. Same source.
- **Factories / fake data:** Rails' own test data is fixtures (`test/fixtures/*.yml`). De-facto alternatives: `factory_bot` 6.7.0, MIT, released 2026-11-26 (https://rubygems.org/gems/factory_bot); `factory_bot_rails` 6.5.1, MIT, 2025-09-05; `faker` 3.8.0, MIT, 2026-04-16 (https://rubygems.org/gems/faker). All seen 2026-12-26.

### Django (pack: Django 6.1.4)
- **Native mechanisms (two, no `seed` command):** (1) fixtures loaded with `manage.py loaddata <name>`, found in each app's `fixtures/` or `FIXTURE_DIRS`; (2) data migrations for data the app must always have. Source: https://docs.djangoproject.com/en/6.1/howto/initial-data/, seen 2026-12-26.
- **Common pattern for dev/staging seed:** a custom management command, `<app>/management/commands/seed.py`, run as `manage.py seed`. Commands must live in an installed app. Source: https://docs.djangoproject.com/en/6.1/howto/custom-management-commands/, seen 2026-12-26. The starter has no app, so a management command cannot be generated without adding an app.
- **Idempotency:** docs say `loaddata` re-reads the fixture each run and "if you change one of the rows created by a fixture and then run loaddata again, you'll wipe out any changes" (rows are keyed by pk, so reloads overwrite, not duplicate). For code seeds, `get_or_create` / `update_or_create` are the ORM's idempotent calls (https://docs.djangoproject.com/en/6.1/ref/models/querysets/; not re-read today).
- **Factories / fake data:** `factory-boy` 3.3.3, MIT, released 2025-02-03 (repo last pushed 2026-01-01: slow but not archived), https://pypi.org/project/factory-boy/; `Faker` 40.83.0, MIT, 2026-12-17, https://pypi.org/project/Faker/. Seen 2026-12-26.

### FastAPI (pack: fastapi-new 0.0.10; no ORM yet)
- **Native mechanism:** none. FastAPI's SQL tutorial has no seeding (https://fastapi.tiangolo.com/tutorial/sql-databases/, 0 matches for "seed", seen 2026-12-26).
- **SQLAlchemy / Alembic:** no seed command. Alembic's cookbook: "Alembic migrations are designed for schema migrations… it's not in fact advisable in the general case to write data migrations that integrate with Alembic's schema versioning model." Source: https://alembic.sqlalchemy.org/en/latest/cookbook.html ("Data Migrations - General Techniques"), seen 2026-12-26. Common pattern: a plain script (`scripts/seed.py` or `app/seed.py`) that opens a Session and inserts with get-or-create / `INSERT … ON CONFLICT DO NOTHING` (PostgreSQL dialect `insert().on_conflict_do_nothing()`; not re-read today).
- Versions: SQLAlchemy 2.1.10 (MIT, 2026-12-04), Alembic 1.20.1 (MIT, 2026-10-22). pypi.org, seen 2026-12-26.
- **Factories / fake data:** `factory-boy` + `Faker` as for Django; `polyfactory` 3.5.0, MIT, 2026-10-21 (Pydantic/dataclass/SQLAlchemy factories, closer to FastAPI's models), https://pypi.org/project/polyfactory/, seen 2026-12-26.

### NestJS (pack: @nestjs/cli 12.1.0; no ORM yet)
- **Native mechanism:** none in Nest itself (the `techniques/sql.md` docs page has 0 matches for "seed": https://github.com/nestjs/docs.nestjs.com/blob/master/content/techniques/sql.md, seen 2026-12-26). Seeding comes from the ORM chosen in D4:
  - **Prisma:** `prisma db seed` runs the command in `migrations.seed` of **`prisma.config.ts`** (e.g. `seed: "tsx prisma/seed.ts"`). "In Prisma ORM v7, seeding is only triggered explicitly by running `npx prisma db seed`. Automatic seeding during `prisma migrate dev` or `prisma migrate reset` has been removed." Seed examples use `upsert` (idempotent). Source: https://www.prisma.io/docs/orm/prisma-migrate/workflows/seeding (page titled "Seeding (Prisma ORM v7)", modified 2026-08-26), seen 2026-12-26. The old `package.json` `"prisma": {"seed": …}` key is the pre-v7 location.
  - Versions: `prisma` CLI 8.0.1 (Apache-2.0, 2026-12-22), `@prisma/client` 7.10.1 (2026-10-15) per npm dist-tags, seen 2026-12-26. See "Not verified".
  - **TypeORM** 1.1.4 (MIT, 2026-12-03): no built-in seeding; its README points to `typeorm-extension` ("Create, drop and seed database"). `typeorm-extension` 4.8.0, MIT, 2026-12-07: `typeorm-extension seed run` / `seed create` (legacy `seed:run`), with `setSeederFactory` factories. Sources: https://github.com/typeorm/typeorm/blob/master/README.md, https://github.com/tada5hi/typeorm-extension/blob/master/README.MD, seen 2026-12-26.
  - **MikroORM:** `@mikro-orm/seeder` 7.2.16 (MIT, 2026-12-18): `npx mikro-orm seeder:run`, `seeder:create DatabaseSeeder`, with factories. Source: https://mikro-orm.io/docs/seeding, seen 2026-12-26.
- **Fake data:** `@faker-js/faker` 10.6.0, MIT, 2026-08-14 (repo pushed 2026-12-26), https://www.npmjs.com/package/@faker-js/faker, seen 2026-12-26.

### Next.js (pack: create-next-app 16.5.3; no ORM yet)
- **Native mechanism:** none in Next.js; seeding belongs to the ORM (D4 lists Prisma and Drizzle for TS).
  - Prisma: as above.
  - **Drizzle:** no `drizzle-kit seed` command; `drizzle-seed` is a library you call from your own script (`await seed(db, schema)`, deterministic via a seed number, `reset(db, schema)` to clear). Source: https://orm.drizzle.team/docs/seed-overview, seen 2026-12-26 (docs install `drizzle-seed@rc`). npm: `drizzle-orm` latest 0.45.4 (Apache-2.0, 2026-10-08), `rc` 1.0.0-rc.6; `drizzle-seed` `latest` is still 0.3.1 (2025-01-29) and its current line is `rc` 1.0.0-rc.5 (2026-10-21).
- **Fake data:** `@faker-js/faker` (above).

### Spring Boot (pack: Boot 4.2.1, web + actuator only)
- **Native mechanism:** `schema.sql` / `data.sql` on the classpath, run by default **only for embedded DBs** (H2, HSQLDB, Derby); `spring.sql.init.mode=always` for others; with Hibernate set `spring.jpa.defer-datasource-initialization=true`. "Using the basic schema.sql and data.sql scripts alongside Flyway or Liquibase is not recommended and support will be removed in a future release." With Flyway, test/dev data goes in a profile-specific `spring.flyway.locations` (e.g. `classpath:/db/migration,classpath:/dev/db/migration`). Source: https://docs.spring.io/spring-boot/how-to/data-initialization.html, seen 2026-12-26. The other common pattern, a `CommandLineRunner` bean under `@Profile("seed")`, is standard Spring but not described on that page.
- Boot 4.2.1 is the current release (repo1.maven.org `spring-boot` maven-metadata, seen 2026-12-26).
- **Fake data:** `net.datafaker:datafaker` 3.0.0, Apache-2.0, released 2026-11-28 (https://github.com/datafaker-net/datafaker); `org.instancio:instancio-core` 6.2.2, Apache-2.0, GitHub release 2026-11-21 (https://github.com/instancio/instancio). Datafaker = realistic values (Faker port); Instancio = fills whole object graphs for tests. Seen 2026-12-26. (search.maven.org's index is stale: it reports 2.4.3 / 5.4.1; repo1 metadata is current.)

### Go (pack: own net/http template, Go 1.27.5)
- **Native mechanism:** none in Go, GORM or sqlc. Common pattern: a separate `cmd/seed/main.go` run with `go run ./cmd/seed`, using `INSERT … ON CONFLICT DO NOTHING` or GORM `FirstOrCreate` / `clause.OnConflict`. (Pattern, not an official source.)
- **Fake data:** `github.com/brianvoe/gofakeit/v7` v7.20.4, MIT, tagged 2026-12-26 (https://proxy.golang.org/github.com/brianvoe/gofakeit/v7/@latest; GitHub "latest release" shows v7.9.0 because later versions are tags only). Alternative `github.com/go-faker/faker/v4` v4.13.0, MIT, 2026-12-18. Seen 2026-12-26.

### Rust (pack: own Axum template)
- **Native mechanism:** none. `sqlx-cli` has `database create/drop` and `migrate add/run/revert`, and no seed command (README has 0 matches for "seed": https://github.com/launchbadge/sqlx/blob/main/sqlx-cli/README.md, seen 2026-12-26). `#[sqlx::test(fixtures(...))]` applies SQL fixture scripts **in tests only** (https://github.com/launchbadge/sqlx/blob/main/src/macros/test.md). Common pattern: a `src/bin/seed.rs` binary or SeaORM's seeding in its own migrator. Versions: sqlx 0.9.1 (2026-11-18), sea-orm 2.0.4 (2026-09-27), crates.io, seen 2026-12-26.
- **Fake data:** `fake` 5.1.0, MIT OR Apache-2.0, 2026-03-16 (https://crates.io/crates/fake), seen 2026-12-26.

### React + Vite
- Web only, no DB: F16 does not apply. No seed target.

### Anonymised copies of production for staging

| Tool | DBs | Licence | Last release | Maintained 2026? |
|---|---|---|---|---|
| PostgreSQL Anonymizer (Dalibo) | PostgreSQL (extension: masking rules as `SECURITY LABEL`s on columns; static, dynamic and dump masking) | PostgreSQL License | 3.4.0, 2026-12-04 | Yes (last activity 2026-12-17). https://gitlab.com/dalibo/postgresql_anonymizer |
| Greenmask | PostgreSQL (production-ready), MySQL (beta) | Apache-2.0 | v0.3.2, 2026-12-13 | Yes (pushed 2026-12-23). `pg_dump`-compatible dump + transform + subset + restore, no extension on the prod server. https://github.com/GreenmaskIO/greenmask |
| nxs-data-anonymizer (Nixys) | PostgreSQL, MySQL/MariaDB/Percona (pipes a dump) | Apache-2.0 | v1.15.0, 2025-09-22 | Slowing (last push 2025-09-22). https://github.com/nixys/nxs-data-anonymizer |
| Neosync | — | — | v0.5.41, 2025-07-11 | **No: repo archived** (pushed 2025-08-30). https://github.com/nucleuscloud/neosync |
| pg-anonymizer | PostgreSQL | MIT | v0.8.1, 2024-02-13 | No (last push 2024-08-30). https://github.com/rap2hpoutre/pg-anonymizer |
| Replibyte (Qovery) | PG, MySQL, MongoDB | GPL-3.0 | v0.10.0, 2022-10-14 | No releases since 2022. https://github.com/Qovery/Replibyte |

All seen 2026-12-26. Can a generated repo ship something on day one? Not usefully: every tool's config names tables and columns (Greenmask transformers per column, Anonymizer labels per column, nxs rules per table/column), and the starters have no tables. None covers MongoDB, DynamoDB, Firestore or SQL Server (other D3 options). It also needs a running production DB and a staging pipeline. Day one: a README section naming the rule ("staging gets seed data or an anonymised copy, never a raw production copy") and the tool for the chosen D3, as a TODO; generate the config later, when the first PII columns exist (a good job for an `impact-check`/`db-migration` style skill).

## Not verified

- Prisma 8: npm `latest` for `prisma` is 8.0.1 (2026-12-22) while `@prisma/client` `latest` is 7.10.1 and the seeding page is titled "Prisma ORM v7". I did not find 8.0.0 in the npm `time` list nor read Prisma 8 release notes, so whether v8 changed where `seed` is configured is unchecked.
- That Rails 8.1.4.1 `rails new --api` writes `db/seeds.rb` (checked on `main`, not on the tag, and not by a run).
- Node type stripping: enabled by default since Node 22.18.0 (https://github.com/nodejs/node/blob/main/doc/changelogs/CHANGELOG_V22.md, "Type stripping is enabled by default", seen 2026-12-26), so `node scripts/seed.ts` should run on the packs' Node 22.22.3/24.15.0. Not run here; only erasable TS syntax (no enums, no decorators) works that way.
- Rust: that adding `src/bin/seed.rs` makes plain `cargo run` (the pack's `dev`) fail with "could not determine which binary to run" unless `default-run = "app"` is set in `[package]`. From Cargo behaviour I know, not re-checked today.
- Spring: a `@Profile("seed")` `CommandLineRunner` with `spring.main.web-application-type=none` in `application-seed.properties` exits after running; not run on Boot 4.2.1.
- Django `get_or_create` / SQLAlchemy `on_conflict_do_nothing` / GORM `FirstOrCreate` docs pages were not re-read today.
- Whether each pack's Dockerfile copies `scripts/` / `cmd/` into the image (needed to seed staging from the deployed image). `.dockerignore` files do not exclude them, but the Dockerfiles were not read.

## Recommendation

**Option A, minimal and stack-native, with the anonymiser half kept as a README TODO (B for that part). Reject C for day one.**

Why: F16's default answer explicitly promises a "seed command for local and staging". A stable `make seed` lets README, CI, `make setup`, and agents point at one thing from day one, and the stub tells the next person (or agent) exactly where real seed data goes once D4 is wired. Rails gets the real thing for free. An anonymiser config has nothing to describe until tables exist.

Mechanics (bootstrap side):
1. Add `seed` to `COMMANDS` in `skills/bootstrap/scripts/packs.py` and a `{{#if pack.seed set}} seed:` target to `templates/common/Makefile.tmpl`, emitted only when F16 = "Seed command…". (While there: add the missing `migrate` target.)
2. Each stub prints one line, e.g. `No seed data yet: this app has no models. Put idempotent seed code here when it does (see docs/stack-conventions.md).`, and exits 0 so `make seed` never fails a fresh repo.
3. Add every stub path to that pack's `coverage.exclude`.
4. Replace the README TODO with: how to run `make seed`; "seed code must be idempotent (safe to re-run)"; and a TODO for the anonymised staging copy naming PostgreSQL Anonymizer or Greenmask when D3 = PostgreSQL (Greenmask also for MySQL, beta), and "no maintained open-source tool found; decide later" otherwise.
5. A line in each `docs/stack-conventions.md.tmpl`: where seeds go, the native command once the ORM exists, the factory library to use in tests (below). Do not add factory libraries to dependencies on day one: there is nothing to build.

Per pack:

| Pack | `seed` command | File generated (path: content) |
|---|---|---|
| rails | `bin/rails db:seed` | none: `db/seeds.rb` from `rails new` already holds the idempotency comment and `find_or_create_by!` example |
| django | `uv run python scripts/seed.py` | `scripts/seed.py`: sets `DJANGO_SETTINGS_MODULE=config.settings_dev` (setdefault), `django.setup()`, prints the "no models yet" line; says to move it to `<app>/management/commands/seed.py` (`manage.py seed`) once the first app exists |
| fastapi | `uv run python scripts/seed.py` | `scripts/seed.py`: prints the "no models yet" line; says to open a SQLAlchemy Session here once D4 is wired |
| nestjs | `node scripts/seed.ts` | `scripts/seed.ts`: erasable-TS stub printing the line; says to switch the target to `prisma db seed` / `typeorm-extension seed run` / `mikro-orm seeder:run` for the D4 ORM |
| nextjs | `node scripts/seed.ts` | `scripts/seed.ts`: same stub; says `prisma db seed` (config in `prisma.config.ts`) or a `drizzle-seed` script |
| spring-boot | `./mvnw spring-boot:run -Dspring-boot.run.profiles=seed` | `src/main/java/com/example/app/SeedRunner.java`: `@Component @Profile("seed")` `CommandLineRunner` that logs the line; `src/main/resources/application-seed.properties`: `spring.main.web-application-type=none` so it exits. Lighter alternative if two files is too much: no stub, README TODO only for this pack |
| go | `go run ./cmd/seed` | `cmd/seed/main.go`: `package main` printing the line |
| rust | `cargo run --bin seed` | `src/bin/seed.rs`: `fn main()` printing the line; plus `default-run = "app"` in `Cargo.toml.tmpl` so `cargo run` (`make dev`) still works |
| react-vite | none | none (no DB) |

When F16 = "Copy production into staging": generate nothing extra, and keep (or add) a README warning that this copies personal data into a less-protected environment.

Factory/fake-data library to name per stack in `stack-conventions.md` (not installed on day one): Ruby `factory_bot` + `faker` (or Rails fixtures); Python `factory-boy` + `Faker` (FastAPI: `polyfactory`); JS/TS `@faker-js/faker` (+ the ORM's seeder factories); Java `datafaker` (values) / `instancio` (object graphs); Go `gofakeit/v7`; Rust `fake`.

This is a decision on defaults and generated files, so per CLAUDE.md it goes through the `decide` skill: this note feeds a research note in `docs/research/` and an ADR.

## What was built (differs from the above)
- **Next.js** gets no seed command: in most profiles the Next.js pack serves a web app whose API is another repo, so it has no database to seed. Its README keeps the TODO.
- **Spring Boot** gets no stub: Spring Initializr picks the Java package at generation, so a runner has no fixed path. Its README TODO says to add a `CommandLineRunner` under a `seed` profile.
- The `migrate` Makefile target (surprise 2 above) is left for its own change.
