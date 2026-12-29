# The ASP.NET Core and Laravel stack packs (D2): versions and choices

Date: 2026-12-27   Needs: a pack for D2 = ASP.NET Core and D2 = Laravel that meets the pack standard (health and readiness, `/api/v1` with OpenAPI 3.1 and a Scalar page, port 8000 from PORT, problem+json with `code` and `request_id`, X-Request-Id, JSON logs, Sentry only with a DSN, CORS from env, pinned lint/format/typecheck/test with coverage, a non-root Dockerfile with a HEALTHCHECK and digest-pinned FROMs, a compose dev block), every version exact and seen today.

How this was checked: the NuGet flat-container API (`api.nuget.org/v3-flatcontainer/<id>/index.json` and each `.nuspec` for the licence), the .NET release index (`builds.dotnet.microsoft.com/dotnet/release-metadata/releases-index.json`), Packagist (`repo.packagist.org/p2/<vendor>/<name>.json`), php.net releases, `docker buildx imagetools inspect` for image digests, the GitHub API for action and script commits. Then real runs: the smoke test (`tests/stackpacks/smoke.py`) in a container until it passed, a compose dev check (health, readiness with a cache, docs page, hot reload, worker) and the production image (non-root, HEALTHCHECK healthy, stop under 1 s). All sources seen 2026-12-27.

## ASP.NET Core

| Choice | Picked | Why, and what was rejected | Source |
|---|---|---|---|
| .NET | 10 LTS: SDK 10.0.405, runtime 10.0.16 | .NET 11 (11.0.101) is STS (18 months). EF Core 10 has a provider for every D3 answer: Npgsql 10.0.4, Oracle MySql.EntityFrameworkCore 10.0.12, SqlServer 10.0.16. Pomelo (the other MySQL provider) stops at 9.0.0 | releases-index.json; NuGet |
| Scaffold | `dotnet new webapi` from Microsoft.DotNet.Web.ProjectTemplates.10.0@10.0.16, installed into a throwaway `--debug:custom-hive` so the machine's template store is untouched (`--force`, since the SDK ships that version) | the generator stays pinned to an exact template version | NuGet; run |
| API docs | Microsoft.AspNetCore.OpenApi (with the SDK, OpenApi3_1) at `/api/v1/schema`, Scalar.AspNetCore 3.6.0 at `/api/v1/docs` (MIT) | Swashbuckle is no longer in the template and emits 3.0 | NuGet |
| Data | EF Core 10.0.16 (+ Design for `dotnet ef`), SQLite when DATABASE_URL is unset; migrations with `dnx dotnet-ef@10.0.16` | MySQL's only EF 10 provider is GPL-2.0-only WITH Universal-FOSS-exception-1.0 (nuspec): fine for linking, named in stack-conventions | NuGet nuspec |
| Errors, health | built-in ProblemDetails + IExceptionHandler; built-in health checks (`/healthz` live, `/readyz` with per-check JSON and 503) | no extra package | docs |
| Logs, Sentry | built-in JSON console logger when LOG_FORMAT=json; Sentry.AspNetCore 7.1.0 only when SENTRY_DSN is set (MIT) | Serilog not needed for one-line JSON | NuGet |
| Cache (D5) | Microsoft.Extensions.Caching.StackExchangeRedis 10.0.16 | | NuGet |
| Jobs (D8 = Hangfire) | Hangfire.AspNetCore 1.8.25 (LGPL-3.0, linking allowed), storage Hangfire.PostgreSql 1.21.1 or Hangfire.SqlServer 1.8.25 by D3, else Hangfire.InMemory 1.0.0; the server runs in-process, so no compose worker | a separate worker process would double the image for no gain at this size | NuGet |
| Tests | xunit.v3.mtp-v2 4.0.4 on Microsoft.Testing.Platform (global.json `test.runner`), Microsoft.AspNetCore.Mvc.Testing 10.0.16, Microsoft.Testing.Extensions.CodeCoverage 18.12.0 for Cobertura | the .NET 10 SDK refuses the VSTest target with MTP-only xunit v3; coverlet needs VSTest | run |
| Lint, format, types | `dotnet format --verify-no-changes`, analyzers at `latest-recommended` with EnforceCodeStyleInBuild, `dotnet build -warnaserror` | | docs |
| Images | build `mcr.microsoft.com/dotnet/sdk:10.0.405@sha256:20ea3ff66cb468380b277c332b64cf816a385e44179a11f43fbd9385de4b0f60`, run `mcr.microsoft.com/dotnet/aspnet:10.0.16@sha256:482bca7e7729e4a3231f67968b91a9ae167943e8d9f1c9b3e8f4ec0216c3afeb` as `$APP_UID`; HEALTHCHECK is `dotnet Api.dll healthcheck` (the image has no curl) | | imagetools |
| Install (setup) | dotnet-install.sh at dotnet/install-scripts commit ee83f9c4 (sha256 082f7685…), `mise use -g dotnet@10.0.405`, winget Microsoft.DotNet.SDK.10 | never piped into a shell | GitHub API |
| CI | actions/setup-dotnet v6.1.0 = 0f4a354dd5547a28c70b7853dbd95d5b67886e73 | | GitHub API |

Security choices: DATABASE_URL's `sslmode`/`sslrootcert` map to the driver's TLS settings, unknown query options are an error, and SQL Server trusts the server certificate only for a loopback host or when the URL asks.

## Laravel

| Choice | Picked | Why, and what was rejected | Source |
|---|---|---|---|
| Framework | laravel/laravel 13.11.0 (framework 13.49.0 locked), `composer create-project --no-install --no-scripts` | Laravel 13 needs PHP ^8.3; PHP 8.6.1 is the newest, the floor is 8.3 | Packagist; php.net |
| API docs | dedoc/scramble 0.13.55: OpenAPI 3.1 from the code at `/api/v1/schema`, its Scalar renderer pinned to @scalar/api-reference 1.89.0 at `/api/v1/docs` | l5-swagger needs hand-written annotations and emits 3.0 | Packagist |
| Sentry | sentry/sentry-laravel 4.32.0, only with SENTRY_DSN | | Packagist |
| Lint, types | laravel/pint 1.33.0, larastan/larastan 3.16.0 (level 8) | | Packagist |
| Tests | PHPUnit 12.5.51 with pcov 1.0.12 | Pest 5 needs PHP 8.4, above the floor | Packagist; PECL |
| Cache (D5) | predis/predis 3.9.0 (3.8.2 until 2026-12-28; refused by composer: advisory PKSA-b9nx-czcm-7mvn covers <=3.8.2) | phpredis needs an extension build | Packagist |
| Jobs (D8 = Laravel queues) | compose `worker` (`queue:work --tries=3`) and `scheduler` (`schedule:work`) | | docs |
| Dev image | `webdevops/php:8.5-alpine@sha256:50cc20b96814e9db654f408145112c8525fe759c39672df14ecffe993dcdaec2` (Composer 2.11.4, pgsql, mysql, redis) | serversideup/php runs as www-data, which cannot write the bind mount's vendor cache | imagetools |
| Production image | `dunglas/frankenphp:1-php8.5@sha256:844173728f930a0d5ce86a2b75255b32966b57842f2a302c63fa2c13db687ffb`, `composer:2.11.4@sha256:e9b7acaf51666397cca0df2e570b7e1bf01a3bb8154737244025b6e215baaa0e`, uid 10001 | one process (no nginx + fpm pair); no Sail | imagetools |
| Install (setup) | PHP: Homebrew on macOS, a person step elsewhere (mise builds PHP from source). Composer 2.11.4: Homebrew, or the release phar checked against sha256 564e8ef1… on Linux | | getcomposer.org |
| CI | shivammathur/setup-php 2.41.0 = c91f2a269170e088f7ac26baf75b2ed61772ce8a | | GitHub API |

## Decision

Ship both packs with the versions above. Re-check them when the next .NET LTS (12) or Laravel major lands.
