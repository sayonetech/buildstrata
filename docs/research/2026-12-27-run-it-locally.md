# How a generated repo runs on a laptop: Compose services, the database driver, and an apps repo's root commands

Date: 2026-12-27   Needs: a project generated with F10/F11/F12 and D3 runs with real commands and no hand-written glue; every image and package pinned (ADR 0011, ADR 0017); one source for the commands the Makefile, CI, Lefthook and the Claude hooks run; nothing that needs an account or a token; works for every pack, not only Django.

Found in the group 1 run (#80): an `apps` repo had no repo-level commands, no `docker-compose.yml`, Django used SQLite although D3 was PostgreSQL, and one part's missing Node version kept every generator from being offered.

## Options

| Question | Options | Facts that matter |
|---|---|---|
| Database image (D3 PostgreSQL) | `postgres:18`, `postgres:18-alpine` | Official image, both multi-platform; 18 is current (tags 18.0 to 18.7 seen). From 18 the image keeps data under a version folder and the volume goes on `/var/lib/postgresql` |
| Database image (D3 MySQL / MongoDB) | `mysql:8.4`, `mongo:8.0` | 8.4 is MySQL's LTS line (8.4.13 seen); Mongo 8.0 is current with 8.3 as a rapid release |
| Cache (D5 Redis / Valkey) | `valkey/valkey:9`, `redis` | Valkey is BSD-3-Clause; 9.2.2 released 2026-12-09. Redis 8 is AGPL/RSAL/SSPL |
| Mail stand-in (F12) | Mailpit, MailHog | Mailpit v1.35.1 released 2026-12-13, MIT, image ships `/mailpit readyz` for health checks. MailHog has had no release in years |
| Env per app in Compose | `env_file` with `required: false` | Compose 2.24+ accepts `required: false`, so `make up` works before `.env` is copied |
| Django database setting | `dj-database-url`, parse `DATABASE_URL` with `urllib.parse` | The stdlib parse is 20 lines and adds no package; the driver is still needed |
| PostgreSQL driver | `psycopg[binary]` 3.3.11 | Django 6.1 supports psycopg 3; `psycopg-binary` is the binary extra as a plain package (the pack argv check rejects `[...]`) |
| MySQL driver | `mysqlclient` 2.3.2 | The driver Django documents for MySQL |
| Mail in Django 6.1 | `MAILERS` with the SMTP backend, `OPTIONS.host/port` | 6.1 replaces the `EMAIL_*` settings with `MAILERS` |
| An apps repo's root commands | one target per app plus repo-wide targets; a task runner; per-app CI workflows | Make is already the entry point of every generated repo; CI, Lefthook and the hooks then run the same `make` targets |

## Findings

- PostgreSQL 18 image: data under `/var/lib/postgresql/18/docker`, mount `/var/lib/postgresql` ([Docker Hub postgres](https://hub.docker.com/_/postgres), seen 2026-12-27). Index digests read with `docker buildx imagetools inspect` on 2026-12-27.
- Mailpit SMTP on 1025, web UI on 8025, `readyz` health command ([mailpit.axllent.org/docs/install/docker](https://mailpit.axllent.org/docs/install/docker/), [GitHub releases](https://github.com/axllent/mailpit/releases), seen 2026-12-27).
- Valkey 9.2.2 ([GitHub releases](https://github.com/valkey-io/valkey/releases), seen 2026-12-27).
- Compose `env_file` long syntax with `required` ([docs.docker.com/reference/compose-file/services/#env_file](https://docs.docker.com/reference/compose-file/services/#env_file), seen 2026-12-27).
- Django 6.1 `MAILERS` and the SMTP backend's `host` and `port` options ([Django 6.1 email topic](https://docs.djangoproject.com/en/6.1/topics/email/), seen 2026-12-27 through Context7).
- psycopg 3.3.11 uploaded 2026-12-23; mysqlclient 2.3.2 uploaded 2026-11-18 ([PyPI](https://pypi.org/project/psycopg/), seen 2026-12-27).

## Not verified

- `make up` building both images end to end: the trial's apps were not created when this was written; the smoke tests build each pack's image alone.
- MongoDB's health command `mongosh` in the 8.0 image (documented, not run here).

## Recommendation

Compose from `data/compose-services.yaml` (one entry per service and answer, pinned by digest, refreshed by `scripts/pin-base-images.py`); the apps from their Dockerfiles when F11 is the full stack, their `.env` plus the service host names. Django reads `DATABASE_URL` and `SMTP_HOST` itself, and the pack adds the driver D3 names through a new `create.extras`. An `apps` repo's root Makefile runs each app's commands; CI, Lefthook and the Claude hooks call `make`. Runner-up for the root commands: a workflow per app, which lost because the hooks and Lefthook would still have nothing to run.
