# Background jobs (D8), email templates (D12/D14), audit log (G5), retention and deletion (G8), backups (K4), load tests (H7) and the version-review reminder (P4) in the backend packs

Date: 2026-12-27   Needs: each of these answers promises something in the generated repo ("Worker template", "emails/ template folder, Mailpit preview", "Audit log module", "Retention jobs, deletion endpoint and runbook, docs/data-retention.md", "restore runbook, restore test reminder", "Load test folder + CI job", "reminder in ROADMAP.md"), and today none is generated or listed in the README. For each backend pack (django, fastapi, nestjs, nextjs, rails, spring-boot, go, rust) we need: one library per answer with a pinned version and an allowed licence (G6 blocks GPL / AGPL in client projects), the smallest code that runs on day one, a Makefile / Compose entry that matches ADR 0023 (run it locally), and no new default for a question under `no_default` (D8 is one).

All facts seen 2026-12-27 unless marked. Versions and dates come from the registries' JSON APIs (pypi.org, registry.npmjs.org, rubygems.org, crates.io, repo1.maven.org, proxy.golang.org, hub.docker.com) and the GitHub API.

## What the questionnaire asks (data/questionnaire.yaml, read today)

| Id | Options (exact) | Default | ask_if | drives |
|---|---|---|---|---|
| D8 | apalis (Rust) / BullMQ / Celery + Beat / Hangfire (.NET) / Laravel queues / Quartz / JobRunr (Java) / River (Go) / Solid Queue / Sidekiq (Ruby) / Temporal / Cloud scheduler + management commands / None | No fixed default (listed in `no_default`) | always | Worker template |
| D12 | AWS SES / SendGrid / Postmark / Mailgun / Resend / None | AWS SES | always | Email backend; Mailpit locally |
| D14 | Templates in code (MJML / HTML + text) / Provider templates (SES / SendGrid / Resend) | Templates in code (MJML / HTML + text) | D12 != None | emails/ template folder, Mailpit preview locally, SPF / DKIM / DMARC checklist |
| G5 | Yes / No | No | always | Audit log module |
| G8 | Retention period per data type + delete-my-data flow / Retention periods only / None | the first | G1 includes GDPR or DPDP, or G2 != None | Retention jobs, deletion endpoint and runbook, docs/data-retention.md |
| K4 | Daily backups, 7-day point-in-time restore, restore test each quarter (…24 h / 4 h) / 30-day point-in-time restore + copy in a second region (…15 min / 1 h) | the first | always | Backup settings in Terraform, restore runbook, restore test reminder |
| H7 | k6 / JMeter / Artillery / None | None | always | Load test folder + CI job |
| P4 | Pin a version, review each quarter (reminder in ROADMAP.md) / Latest at build time | the first | **never** | API version in config, upgrade checklist |

Repo facts that shape the answer:
- Only rails and django wire a database today (docs/research/2026-12-26-seed-command.md). fastapi, nestjs, nextjs, spring-boot, go and rust have no ORM, so a job library that stores jobs in the database, an audit table or a purge job has nothing to attach to until D4 is wired.
- The rails pack runs `rails new … --skip-solid` (stack-packs/rails/pack.yaml), so Solid Queue is **not** installed.
- `data/compose-services.yaml` already runs Mailpit (`axllent/mailpit:v1.35`, digest-pinned) when F12 includes Mailpit, and Valkey when D5 = Redis / Valkey or B5 = Redis Streams. `data/env-vars.yaml` already writes `SMTP_HOST=localhost`, `SMTP_PORT=1025`, `EMAIL_FROM=`, and `REDIS_URL` under the same conditions.
- P4 sits in section P, "Platform apps (asked only if A12 is not just Standalone)", but its `ask_if` is `never`, so its default is applied to every project. This is the same fault as P12 (the Shopify settings in a standalone project).
- The test fixture's profile (tests/bootstrap/golden/clinic) answers D2 = FastAPI, D3 = PostgreSQL, D4 = SQLAlchemy, D8 = Celery + Beat, D12 = AWS SES, D14 = templates in code, G5 = Yes, G8 = the first option, H7 = k6, K4 = the first option, G1 = DPDP Act (India), G6 = block GPL / AGPL.

## Options

### D8 background jobs, per pack

| Pack | D8 answer it serves | Library (pinned) | Licence | Store | Maintained? |
|---|---|---|---|---|---|
| django | Celery + Beat | `celery[redis]==5.7.0` (2026-11-05) | BSD-3-Clause | Redis / Valkey | yes |
| django | Other: Django tasks (built in since 6.0) | `django-tasks-db==0.13.0` (2026-08-28) for the worker, `django-crontask==2.3.0` (2026-12-02) for schedules | BSD-3-Clause, BSD | the app's DB | yes |
| django, fastapi | Other: Procrastinate | `procrastinate[django]==3.12.0` / `procrastinate==3.12.0` (2026-11-19) | MIT | PostgreSQL 15+ only | yes (repo pushed 2026-12-22) |
| fastapi | Celery + Beat | `celery[redis]==5.7.0` | BSD-3-Clause | Redis / Valkey | yes |
| fastapi | Other: arq | `arq==0.28.0` (2026-04-16) | MIT | Redis | slower releases |
| nestjs | BullMQ | `@nestjs/bullmq@12.1.0` + `bullmq@6.9.3` (2026-12-26) + `ioredis@6.2.0` | MIT | Redis, or PostgreSQL via `createPostgresBackend` + `pg@8.23.1` | yes |
| nextjs | BullMQ | `bullmq@6.9.3` + `ioredis@6.2.0` | MIT | Redis / PostgreSQL | yes |
| rails | Solid Queue / Sidekiq (Ruby) | `solid_queue 1.7.2` (2026-11-03), `mission_control-jobs 1.3.1` (optional UI) | MIT | the app's DB | yes |
| rails | (the Sidekiq half) | `sidekiq 8.1.8` | **LGPL-3.0** (+ Redis) | Redis | yes |
| spring-boot | Quartz / JobRunr (Java) | `spring-boot-starter-quartz` 4.2.1 (manages `quartz` 2.5.2) | Apache-2.0 | memory or JDBC | yes |
| spring-boot | (the JobRunr half) | `org.jobrunr:jobrunr-spring-boot-4-starter:9.1.1` (2026-12-18) | **LGPL-3.0-or-later** or commercial | the app's DB | yes |
| spring-boot | any, for plain schedules | `@EnableScheduling` + `@Scheduled` (in Spring, no dependency) | Apache-2.0 | none (in process) | yes |
| go | River (Go) | `github.com/riverqueue/river v0.51.3` (2026-12-18) + `riverpgxv5` | **MPL-2.0** | PostgreSQL only | yes (6k stars) |
| rust | apalis (Rust) | `apalis 1.5.0` (MIT OR Apache-2.0), `apalis-cron 1.6.0` (MIT), `apalis-postgres 1.3.0` (MIT) or `apalis-redis 1.6.0` | MIT / Apache-2.0 | PostgreSQL or Redis | yes (pushed 2026-12-25) |
| any | Cloud scheduler + management commands | none: a CLI entry point the cloud scheduler calls | — | — | — |
| any | Temporal, Hangfire, Laravel queues | not researched here: no pack for .NET / PHP, Temporal needs its own server | — | — | — |

### D14 email templates, per pack

| Pack | Send through | Templates | Licence |
|---|---|---|---|
| django | `django.core.mail` (SMTP backend; Mailpit locally) + `django-anymail==15.3` for the D12 API | Django templates `templates/emails/*.html` + `.txt`; MJML via `mjml-python==1.5.0` (Rust MRML, no Node) | BSD-3-Clause, MIT |
| fastapi | `fastapi-mail==1.6.9` (SMTP) | Jinja2 `emails/*.html.j2` + `.txt.j2`; MJML via `mjml-python==1.5.0` | MIT |
| nestjs, nextjs | `nodemailer@11.4.1` (SMTP) | `mjml@5.4.1` compiled at build time, or React Email `react-email@6.11.23` | MIT-0, MIT |
| rails | Action Mailer (built in; SMTP) | ERB `app/views/*_mailer/*.html.erb` + `.text.erb`; MJML via `mjml-rails 5.0.0` + `mrml 1.10.0` (no Node) | MIT |
| spring-boot | `spring-boot-starter-mail` 4.2.1 (Jakarta Mail 2.1.5 / Angus 2.0.5) | Thymeleaf 3.1.7 (`spring-boot-starter-thymeleaf`) HTML + text; no native MJML found | Apache-2.0, EPL/EDL (Angus) |
| go | `github.com/wneessen/go-mail v0.8.2` (MIT) | `html/template` + `text/template` (standard library); MJML only via the young `gomjml v0.16.0` | MIT, BSD |
| rust | `lettre 0.11.27` (MIT) | `askama 0.16.1` (MIT OR Apache-2.0); MJML via `mrml 7.0.0` (MIT) | MIT |

### G5 audit log, per pack

| Pack | Package | Licence | Needs |
|---|---|---|---|
| django | `django-auditlog==3.4.3` (2026-12-13; classifiers list Django 6.0 and 6.1) | MIT | Django ORM (wired) |
| django (alt.) | `django-simple-history==3.13.0` (full row history) | BSD | |
| rails | `paper_trail 17.0.1` (2026-12-21; activerecord >= 7.1, Ruby >= 3.2) | MIT | Active Record (wired) |
| rails (alt.) | `logidze 1.4.2` (PostgreSQL triggers), `audited 5.8.0` (last release 2024-11-08) | MIT | |
| spring-boot | `hibernate-envers` 7.4.18.Final (the Hibernate version Boot 4.2.1 manages) or `javers-spring-boot-starter-sql 7.14.2` | LGPL-2.1 (Hibernate; not re-checked today), Apache-2.0 (JaVers) | JPA, not in the starter |
| fastapi, nestjs, nextjs, go, rust | no standard package: an append-only `audit_log` table written by our own small helper | — | D4 wired first |

### H7 load testing

| Tool | Version | Licence | Runs as | Script language |
|---|---|---|---|---|
| k6 | v2.4.0 (2026-11-12); 1.8.3 kept in parallel; Docker `grafana/k6:2.4.0` exists | AGPL-3.0 | separate binary / container | JavaScript (ES modules) |
| Locust | 2.48.0 (2026-12-02) | MIT | Python package | Python |
| Artillery | 2.0.34 (2026-08-14) | MPL-2.0 | npm package | YAML + JS |
| JMeter | not checked today | Apache-2.0 | Java app | XML test plans |

## Findings

### D8: Django
- Django 6's tasks framework "does not provide a worker mechanism to run Tasks"; the built-in `ImmediateBackend` and `DummyBackend` are "for development and testing only"; production needs a third-party backend with a worker. Tasks live in `tasks.py` by convention, are defined with `@task`, enqueued with `.enqueue()`, and should be enqueued with `transaction.on_commit` inside a transaction. ([Django 6.1 Tasks](https://docs.djangoproject.com/en/6.1/topics/tasks/), seen 2026-12-27)
- `django-tasks-db` 0.13.0 is "An ORM-based backend for Django Tasks": `INSTALLED_APPS += ["django_tasks_db"]`, `TASKS = {"default": {"BACKEND": "django_tasks_db.DatabaseBackend"}}`, worker `./manage.py db_worker`. Works on any Django database, so it also fits the pack's SQLite fallback. ([PyPI](https://pypi.org/project/django-tasks-db/), seen 2026-12-27). `django-crontask` 2.3.0 adds crontab schedules on top of Django tasks (built on APScheduler) ([PyPI](https://pypi.org/project/django-crontask/), seen 2026-12-27).
- Procrastinate: "PostgreSQL-based Task Queue", needs PostgreSQL 15+, has Django integration: `INSTALLED_APPS += ["procrastinate.contrib.django"]`, tasks with `@app.task` from `procrastinate.contrib.django`, worker `./manage.py procrastinate worker`, its tables come in through `./manage.py migrate`. Periodic tasks: `@app.periodic(cron="0 * * * *")`, deferred once per period even with several workers. ([README](https://github.com/procrastinate-org/procrastinate), [Django how-to](https://procrastinate.readthedocs.io/en/stable/howto/django/configuration.html), [cron how-to](https://procrastinate.readthedocs.io/en/stable/howto/advanced/cron.html), all read through the repo's docs/ folder, seen 2026-12-27). It does not work on SQLite or MySQL, so it only fits D3 = PostgreSQL.
- Celery: `celery -A proj worker`, `celery -A proj beat`; beat must run once ("You have to ensure only a single scheduler is running for a schedule at a time, otherwise you'd end up with duplicate tasks"); `worker -B` embeds beat and "isn't recommended for production use". ([Celery periodic tasks](https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html), seen 2026-12-27). Celery needs a broker: with D8 = Celery + Beat the Valkey service and `REDIS_URL` must be generated even when D5 = None (today they key on D5 / B5 only).
- None of Procrastinate or Django tasks is a D8 option. A project that wants them answers "Other". Adding options is a questionnaire change that needs its own ADR (not proposed here).

### D8: FastAPI
- FastAPI has no job runner. With D8 = Celery + Beat the minimal worker is a `worker.py` holding `Celery("app", broker=os.environ["REDIS_URL"])`, one `@celery.task`, and `beat_schedule`. With Other: Procrastinate, `procrastinate.App(connector=PsycopgConnector(...))`, `procrastinate worker` and `procrastinate schema --apply` (Procrastinate also has an `alembic` extra for teams on SQLAlchemy). Versions above.

### D8: Rails
- `bin/rails solid_queue:install` "will configure Solid Queue as the production Active Job backend, create the configuration files `config/queue.yml` and `config/recurring.yml`, and create the `db/queue_schema.rb`. It'll also create a `bin/jobs` executable". A single database is possible: "Copy the contents of `db/queue_schema.rb` into a normal migration and delete `db/queue_schema.rb`" (the README recommends a separate database). In development the Puma plugin (`plugin :solid_queue if ENV["SOLID_QUEUE_IN_PUMA"] || Rails.env.development?`) or `bin/jobs` runs it. Recurring tasks go in `config/recurring.yml` with `class:` or `command:` and a Fugit `schedule:` ("every day at 9am"); the installer adds an hourly job that clears finished jobs. `bin/jobs check` validates the config in CI. ([Solid Queue README](https://github.com/rails/solid_queue), seen 2026-12-27)
- Sidekiq 8.1.8 is LGPL-3.0 and needs Redis ([RubyGems](https://rubygems.org/gems/sidekiq), seen 2026-12-27). Solid Queue serves the D8 answer "Solid Queue / Sidekiq (Ruby)" with no new service and an MIT licence.

### D8: NestJS and Next.js
- Nest: "`npm install --save @nestjs/bullmq bullmq ioredis`"; consumers are `@Processor('name')` classes registered as providers. BullMQ now has pluggable backends: `BullModule.forRoot({ backendFactory: createPostgresBackend, connection: {…, migrate: true} })`, which "creates BullMQ's tables at startup, in a `bullmq` schema of their own", needing `pg` instead of `ioredis`. ([Nest docs source, content/application/queues.md](https://github.com/nestjs/docs.nestjs.com/blob/master/content/application/queues.md), seen 2026-12-27)
- Schedules: `queue.upsertJobScheduler('id', { pattern: '0 15 3 * * *' }, { name, data, opts })`; upsert avoids duplicates across deploys; "use `tz: 'UTC'`". Job Schedulers replace repeatable jobs from v5.16.0. ([BullMQ Job Schedulers](https://docs.bullmq.io/guide/job-schedulers), seen 2026-12-27)
- Next.js runs no long-lived process of its own; a BullMQ worker is a separate Node entry (`worker.ts`) and a separate Compose service. On F2 = Vercel / Netlify there is nowhere to run it (see Not verified).

### D8: Spring Boot
- A scheduler is auto-configured with `@EnableScheduling`; a `ThreadPoolTaskScheduler` "uses one thread by default" (virtual threads give a `SimpleAsyncTaskScheduler`), tuned under `spring.task.scheduling`. ([Spring Boot reference, Task Execution and Scheduling](https://docs.spring.io/spring-boot/reference/features/task-execution-and-scheduling.html), seen 2026-12-27)
- Quartz: `spring-boot-starter-quartz` 4.2.1, Boot 4.2.1 manages `quartz.version` 2.5.2 (spring-boot-dependencies-4.2.1.pom, seen 2026-12-27); Quartz repo Apache-2.0, pushed 2026-12-14.
- JobRunr 9.1.1 ships `jobrunr-spring-boot-4-starter`; its POM lists "GNU Lesser General Public License v3.0 or later" and "Commercial License" ([License.md](https://github.com/jobrunr/jobrunr/blob/master/License.md), Maven Central POM, seen 2026-12-27). LGPL is not blocked by G6's first option ("Block GPL / AGPL"), but a licence checker that matches the string "GPL" would flag it; Quartz avoids the question.

### D8: Go and Rust
- River: `river.NewPeriodicJob(river.PeriodicInterval(15*time.Minute), …, &river.PeriodicJobOpts{RunOnStart: true})` passed in `river.Config{PeriodicJobs: …}`; cron via `robfig/cron/v3`. Periodic jobs are run by the elected leader and can be skipped across a leader change; the docs pair them with unique jobs and RunOnStart. Client built on `riverpgxv5.New(dbPool)`: PostgreSQL only. ([River periodic jobs](https://riverqueue.com/docs/periodic-jobs), seen 2026-12-27). Licence MPL-2.0 (GitHub API), file-level copyleft: fine to use unmodified.
- apalis: core `MIT OR Apache-2.0`; `apalis-cron`, `apalis-postgres` (repo apalis-dev/apalis-postgres) and `apalis-redis` MIT (crates.io + GitHub API, seen 2026-12-27). API of 1.x not read today (see Not verified).

### D12 / D14: email
- Every D12 provider takes SMTP, so one SMTP code path serves Mailpit locally and the provider in staging/production: Amazon SES SMTP interface ([AWS docs](https://docs.aws.amazon.com/ses/latest/dg/send-email-smtp.html)), Postmark `smtp.postmarkapp.com` port 587 ([Postmark](https://postmarkapp.com/developer/user-guide/send-email-with-smtp)), Resend SMTP on 25 / 587 / 2587 ([Resend changelog](https://resend.com/changelog/smtp-service)); all seen 2026-12-27. SendGrid and Mailgun SMTP: see Not verified. API sending (webhooks for bounces, tags) stays the D12-specific step: `django-anymail` 15.3 lists Amazon SES, SendGrid, Postmark, Mailgun and Resend ([Anymail ESPs](https://anymail.dev/en/stable/esps/), seen 2026-12-27).
- Mailpit: SMTP on 1025, web UI on 8025 ([README](https://github.com/axllent/mailpit), v1.35.1 released 2026-12-13, MIT, seen 2026-12-27). Already in `data/compose-services.yaml`.
- MJML without Node: `mjml-python` 1.5.0 (MIT, Rust MRML binding, PyPI), `mrml` gem 1.10.0 (MIT; "Ruby wrapper for MRML"), and `mjml-rails` documents "Using MRML with included binaries … no external dependencies" with `use_mrml` ([mjml-rails README](https://github.com/sighmon/mjml-rails), seen 2026-12-27). `mrml` crate 7.0.0 (MIT). Node packs use `mjml` 5.4.1 (MIT). Go has only `gomjml` v0.16.0 (MIT, 126 stars) and Java nothing checked: those two packs use plain HTML + text templates, which D14's own option text allows ("MJML / HTML + text").
- React Email: install `react-email`, components import from `"react-email"`; `@react-email/components` is now marked "Package no longer supported" on npm ([README](https://github.com/resend/react-email), npm, seen 2026-12-27). An alternative for the Node packs, not D14's wording.

### G5: audit log
- `django-auditlog` 3.4.3: MIT, requires `Django>=4.2`, classifiers include Django 6.1 (PyPI, seen 2026-12-27; docs at [django-auditlog.readthedocs.io](https://django-auditlog.readthedocs.io/en/latest/)).
- `paper_trail` 17.0.1: MIT, `activerecord >= 7.1`, `request_store ~> 1.4`, Ruby >= 3.2 (RubyGems API, seen 2026-12-27; [repo](https://github.com/paper-trail-gem/paper_trail)).
- Hibernate 7.4.18.Final is the version Boot 4.2.1 manages; Envers needs JPA entities, which the starter does not have.
- G5 asks only Yes / No. The smallest useful generated piece for every pack: a documented `audit_log` shape (who, what action, which object type and id, when, from which request id, before/after as JSON with personal fields masked), written append-only. For Django and Rails, the package does this; elsewhere it waits on D4.

### G8: retention and deletion
- DPDP Rules 2025 (secondary summaries; primary gazette not read): Rule 6(1)(e) keeps logs and related personal data for one year to investigate unauthorised access; Rule 8 sets erasure after the purpose ends (three years of inactivity for named classes of large platforms in the Third Schedule) and a notice at least 48 hours before erasure; Rule 8(3) keeps processing logs at least one year. ([dpdpa.com summary](https://www.dpdpa.com/dpdparules.html), [JD Supra](https://www.jdsupra.com/legalnews/india-notifies-final-rules-for-digital-4904901/), seen 2026-12-27)
- GDPR Article 17 (erasure "without undue delay") and Article 12(3) (answer within one month) ([EUR-Lex 2016/679](https://eur-lex.europa.eu/eli/reg/2016/679/oj), not re-read today).
- So the generated pieces must leave room for legal holds and a minimum log retention, not delete on request blindly. Nothing here is legal advice; the generated doc says the periods are the client's to set.

### K4: backups
- K4's `drives` puts backup settings in Terraform (the infra repo). What an app repo can hold: `docs/runbooks/restore.md` (the steps to restore to a point in time into a new instance, run migrations check, smoke test, switch the connection string, record how long it took against the RTO), and a reminder of the quarterly restore test (K4's first option says "restore test each quarter"). PostgreSQL's own point-in-time recovery basis: [Continuous archiving and PITR](https://www.postgresql.org/docs/current/continuous-archiving.html) (resolves, seen 2026-12-27; managed-database specifics not read).

### H7: k6 and its licence
- k6 is AGPL-3.0 (GitHub API). A k6 maintainer, asked whether test scripts must be published: "Yes, absolutely. You can run k6 locally or in kubernetes, and keep your test cases private… The OSS license (AGPLv3) controls what can be done with the k6 source code, in terms of modifications, distribution and running it as part of an offered service". The copyleft applies to modifying or distributing k6 or linking its code. ([Grafana community, "K6 licensing AGPLv3"](https://community.grafana.com/t/k6-licensing-agplv3/99686), posts from 2020, seen 2026-12-27). Not a legal opinion, and dated.
- So a generated `loadtest/smoke.js` that `import http from 'k6/http'` and is run by the k6 binary or the `grafana/k6` image is the team's own code; k6 is a tool, never a dependency in the lockfile, so G6's licence check never sees it. Do not install k6 through npm (the `k6` npm name is an unrelated 0.0.0 package from 2017, AGPL-3.0). The same reasoning already holds for Renovate (AGPL-3.0, GitHub API), which Buildstrata already generates config for.
- Minimal script and run command, from [Running k6](https://grafana.com/docs/k6/latest/get-started/running-k6/) (seen 2026-12-27): `export const options = { vus: 10, duration: '30s' }; export default function () { http.get(url); sleep(1); }`, with `check(res, { 'status was 200': (r) => r.status == 200 })`; Docker form `docker run --rm -i grafana/k6 run - <script.js`.
- Docker Hub has `grafana/k6:2.4.0` (HTTP 200) and `1.8.3`; it must be pinned by digest like the other images (ADR 0011).

### P4: the quarterly review
- endoflife.date has a JSON API (`https://endoflife.date/api/v1/products/<product>/`, e.g. django: 6.1 EOL 2027-12-31, 6.0 EOL 2027-04-30, 5.2 EOL 2028-04-30) ([API docs](https://endoflife.date/docs/api/v1/), seen 2026-12-27); MIT.
- Renovate's Dependency Dashboard issue lists pending and held-back updates ([docs](https://docs.renovatebot.com/key-concepts/dashboard/), resolves, seen 2026-12-27; the generated renovate.json does not turn it off).
- P4 is about platform API versions (Shopify, Slack…). A quarterly review of runtimes and frameworks is useful to every project but is not what P4 asks.

## Not verified

- Every generated snippet below is unrun: no pack has been generated with a worker, mailer, audit package or k6 script yet. Each needs the "real run" the stack-packs note had before it is pinned in a pack.yaml.
- apalis 1.x API (worker builder, `apalis-cron` usage) not read; only versions and licences.
- Whether Nest CLI 12 supports `nest start --entryFile worker` for a second entry point.
- Node 22's type stripping running a BullMQ `worker.ts` for nextjs (nestjs' decorators cannot be type-stripped, so Nest needs its compiled `dist/worker.js`).
- SendGrid (`smtp.sendgrid.net`) and Mailgun SMTP not re-read today.
- Hibernate's licence (LGPL-2.1 assumed) and the Hibernate Envers module setup under Boot 4.
- Whether mjml-rails 5.0.0 with `use_mrml` works in an API-only Rails app (no view layer for mail is skipped by `--api`? Action Mailer views stay, assumed).
- DPDP Rules read only through secondary summaries; gazette G.S.R. 846(E) not opened.
- JMeter version; Locust and Artillery script shapes.
- Where a BullMQ / Celery / River worker runs on F2 = Vercel / Netlify (no long-lived processes).
- Managed-database backup limits (RDS PITR window, cross-region copies in ap-south-2): infra, not read.

## Recommendation

**One rule for all seven areas:** generate the smallest piece that runs on day one for the pack and the answer, and where the pack has no database (D4 not wired) generate the doc and the Make target with a clear TODO instead of code that cannot run. Every new library goes into pack.yaml with `==`/`@` pins, a Makefile target, and a Compose service where it is a process.

### D8 (no default: the answer picks, the pack implements; unmatched answers get a README TODO)

| Pack | D8 answer | Add | Files | Make / Compose | Scheduled job |
|---|---|---|---|---|---|
| django | Celery + Beat | `celery[redis]==5.7.0` | `config/celery.py` (app, `autodiscover_tasks`), `config/__init__.py` import, `jobs/tasks.py` with `ping()` | `make worker` = `uv run celery -A config worker -B -l info` (dev only, `-B` per docs); Compose `worker` + `beat` services from the app image, and Valkey forced on | `beat_schedule` entry for `jobs.tasks.purge_expired` (G8) daily |
| django | Other: Django tasks | `django-tasks-db==0.13.0`, `django-crontask==2.3.0` | `TASKS` setting, `jobs/tasks.py` with `@task def ping()` | `make worker` = `uv run python manage.py db_worker` | `django-crontask` entry |
| django / fastapi | Other: Procrastinate (only when D3 = PostgreSQL) | `procrastinate[django]==3.12.0` / `procrastinate==3.12.0` | `jobs/tasks.py` with `@app.task` + `@app.periodic(cron=…)` | `make worker` = `uv run python manage.py procrastinate worker` / `uv run procrastinate --app=jobs.app worker` | periodic purge |
| fastapi | Celery + Beat (the fixture's answer) | `celery[redis]==5.7.0` | `worker.py` (Celery app reading `REDIS_URL`, `ping` task, `beat_schedule`) | `make worker` = `uv run celery -A worker worker -B -l info`; Compose `worker`, `beat`; Valkey forced on | as django |
| rails | Solid Queue / Sidekiq (Ruby) → Solid Queue | `bundle add solid_queue --version=1.7.2`, then `bin/rails solid_queue:install`, single-database variant (schema copied into a migration) | `app/jobs/ping_job.rb`, `config/recurring.yml` | `make worker` = `bin/jobs`; Compose `worker` running `bin/jobs`; CI step `bin/jobs check` | `recurring.yml` entry `purge_expired: { class: PurgeExpiredJob, schedule: every day at 3am }` |
| nestjs | BullMQ | `@nestjs/bullmq@12.1.0`, `bullmq@6.9.3`; `ioredis@6.2.0` when D5 = Redis / Valkey, else `pg@8.23.1` + `createPostgresBackend` when D3 = PostgreSQL | `src/jobs/jobs.module.ts`, `src/jobs/ping.processor.ts` (`@Processor('default')`), `src/worker.ts` (`NestFactory.createApplicationContext`) | `make worker` = `pnpm exec nest start --entryFile worker` (to verify); Compose `worker` running `node dist/worker.js` | `upsertJobScheduler('purge-expired', { pattern: '0 0 3 * * *', tz: 'UTC' })` at worker start |
| nextjs | BullMQ | `bullmq@6.9.3` (+ `ioredis` or `pg` as above) | `worker.ts`, `lib/queue.ts` | `make worker` = `node worker.ts` (to verify); Compose `worker`; README warns it needs a host with long-lived processes | as nestjs |
| spring-boot | Quartz / JobRunr (Java) → `@Scheduled` now, Quartz when jobs must persist | none for `@Scheduled`; `spring-boot-starter-quartz` (Boot-managed) for persistence. JobRunr only on request (LGPL / commercial) | `@EnableScheduling` on a `SchedulingConfig`, `jobs/PurgeExpiredJob.java` with `@Scheduled(cron = "0 0 3 * * *", zone = "UTC")` | runs in the app process: no worker target | the `@Scheduled` method |
| go | River (Go) (only when D3 = PostgreSQL) | `github.com/riverqueue/river v0.51.3`, `riverdriver/riverpgxv5`, `jackc/pgx/v5` | `cmd/worker/main.go`, `internal/jobs/ping.go` (args + worker) | `make worker` = `go run ./cmd/worker`; migrations via River's migrate CLI in `make migrate` | `river.NewPeriodicJob` with `cron.ParseStandard("CRON_TZ=UTC 0 3 * * *")` + unique job |
| rust | apalis (Rust) | `apalis 1.5.0`, `apalis-cron 1.6.0`, `apalis-postgres 1.3.0` (D3 = PostgreSQL) or `apalis-redis 1.6.0` | `src/bin/worker.rs`, `src/jobs/mod.rs` | `make worker` = `cargo run --bin worker`; Compose `worker` | apalis-cron schedule (API to verify) |
| any | Cloud scheduler + management commands | none | one CLI entry per job (`manage.py purge_expired`, `bin/rails runner`, `cmd/purge`, …) + `docs/runbooks/scheduled-jobs.md` naming the cloud scheduler (F2) | `make purge` | the cloud scheduler calls it (Terraform side) |
| any | None | nothing | — | — | G8's purge job becomes a documented manual command |

Other rules: an answer that does not match the pack's language (BullMQ on Django, Hangfire, Laravel queues, Temporal) gets a README TODO naming the gap. Any worker is added to coverage `exclude` like `scripts/seed.py`. Open question for an ADR, not this note: add "Procrastinate (Python, PostgreSQL)" and "Django tasks (Django 6+)" to D8's options.

### D12 / D14

- One SMTP path everywhere: read `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`; Mailpit locally (already in Compose and .env.example), the D12 provider's SMTP endpoint in staging/production. Provider API SDKs and webhooks stay a TODO per D12.
- D14 = templates in code: one example `welcome` email as HTML + text, in `emails/` (or the stack's place: `templates/emails/` for Django, `app/views/user_mailer/` for Rails, `src/main/resources/templates/emails/` for Spring), plus `make mail-preview` = send the example to Mailpit. MJML where a Node-free compiler exists: django/fastapi `mjml-python==1.5.0`; rails `mjml-rails 5.0.0` + `mrml 1.10.0` with `use_mrml`; nestjs/nextjs `mjml@5.4.1`; rust `mrml 7.0.0`. Go (`html/template` + `text/template`) and Spring (Thymeleaf via `spring-boot-starter-thymeleaf`) use HTML + text only. Senders: django `django.core.mail` (+ `django-anymail==15.3` when the API is wanted), fastapi `fastapi-mail==1.6.9`, Node `nodemailer@11.4.1`, rails Action Mailer, spring `spring-boot-starter-mail`, go `github.com/wneessen/go-mail v0.8.2`, rust `lettre 0.11.27` + `askama 0.16.1`.
- D14 = provider templates: generate only the sender and a `docs/email.md` listing template ids; no `emails/` folder.
- Both: `docs/email.md` with the SPF / DKIM / DMARC checklist for the sender domain (D14 `drives`).

### G5 = Yes

- django `django-auditlog==3.4.3` (register the models as they are added; `auditlog` in `INSTALLED_APPS`); rails `paper_trail 17.0.1` (`bin/rails generate paper_trail:install`, to verify on 8.1.4.1); all others: `docs/audit-log.md` with the table shape above and a TODO tied to D4, plus the `security-reviewer` checklist line "every write to personal data leaves an audit row". Spring: Hibernate Envers once JPA is added (Boot-managed 7.4.18.Final).

### G8

- Always (first two options): `docs/data-retention.md` (a table: data type, where stored, retention period, legal basis, who may change it; pre-filled rows "audit log", "application logs", "backups" with the DPDP one-year log floor noted when G1 includes DPDP), and a retention config (`config/retention.yaml` or the stack's settings) read by one `purge_expired` job registered on the D8 scheduler (or a CLI command with D8 = None / Cloud scheduler). The job is a no-op until models exist, and logs what it would delete.
- First option adds: a deletion endpoint stub (`DELETE /v1/me` or `POST /v1/me/deletion-requests`) that records the request and returns 202, a `process_deletion_requests` job, and `docs/runbooks/delete-my-data.md`. Runbook outline: 1 verify identity; 2 record the request (date, channel); 3 check legal holds and minimum retention (logs, invoices, DPDP one year); 4 erase or anonymise in the primary DB; 5 queue removal from search, caches, files (D10/D13), email provider lists (D12), analytics; 6 backups expire on their own schedule (state the window, do not edit backups); 7 confirm to the person within the law's deadline (GDPR one month); 8 keep a minimal record that the request was handled.

### K4

- App repo: `docs/runbooks/restore.md` (outline above) and a ROADMAP.md line "Restore test due each quarter: last done —" for the first option; the second option adds "and confirm the second-region copy restores". Backup settings themselves stay in the infra repo (Terraform), as K4's `drives` says.

### H7 = k6

- `loadtest/smoke.js` (10 VUs, 30 s, one `check` on the health path the pack already declares, `BASE_URL` from env), `make loadtest` = `docker run --rm -i -e BASE_URL grafana/k6:2.4.0@sha256:<digest> run - < loadtest/smoke.js` (digest pinned by `scripts/pin-base-images.py`, ADR 0011), and a manual-dispatch CI job (`workflow_dispatch` against staging), never on every PR. A note in the README: k6 is AGPL-3.0 and is run, not linked; scripts stay the team's. Runner-up: Locust (MIT) when the team wants Python scripts; Artillery (MPL-2.0) for YAML scenarios. JMeter: README TODO.

### P4

- Fix the gating first: P4 (like P12) applies only when A12 includes a platform. Then, when it applies, ROADMAP.md gets a "Version reviews" section: "Each quarter (next: <first day of next quarter>): check the pinned <platform> API version against the platform's deprecation calendar, the runtimes and frameworks against endoflife.date (`https://endoflife.date/api/v1/products/<name>/`), and the Renovate Dependency Dashboard issue; record the result in docs/adr if a version changes." For standalone projects the same line minus the platform API is still worth generating, but that is a new default and needs its own decision.

Runner-ups and why they lost: Celery as the one Python default (D8 has no default by rule, and Celery adds Redis where Procrastinate / Django tasks reuse the database); Sidekiq and JobRunr (LGPL, extra service or commercial edition); React Email over MJML for Node (D14's option text says MJML); Locust over k6 (H7's options name k6, not Locust).
