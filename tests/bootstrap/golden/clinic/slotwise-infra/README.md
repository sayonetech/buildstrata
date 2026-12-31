# SlotWise

Appointment booking for a chain of 12 small clinics: patients book on a web portal or mobile app, front desk and doctors use a staff dashboard.

`CLAUDE.md` holds the rules for people and coding agents working in this repo. `ROADMAP.md` has the phases and `STATE.md` says where the project is.

## Getting started

Set the repo up once after cloning, with the command for your system:

```
macOS, Linux, WSL:  ./setup        (or make setup)
Windows:            .\setup.cmd    (PowerShell or Command Prompt)
```

It installs mise into your home folder (a pinned version, checked against its SHA-256; no admin rights, nothing in your shell's files), then the tools pinned in `mise.toml`, this repo's dependencies, `.env` from `.env.example` when there is none, the git hooks, and checks the programs (`.buildstrata/tools.json` lists them). What only you can install, such as Docker, it names with the command or link. `make setup` then also installs the Claude Code plugins the workflow uses; if Claude Code or Buildstrata is missing, it prints the commands that install them. Safe to run again.

Every command in this README also runs without make: `bin/mise run test` (Windows: `bin\mise run test`), and `bin/mise tasks` lists them.

Before the first pull request, put the real owner in `CODEOWNERS` (it names a placeholder): Buildstrata does not know your GitHub users or teams.

## How we build a feature

Every feature follows the same steps. Each step is a Superpowers skill; start it by describing the work to Claude, or type `/` and its name. `.claude/skills/build-feature` lists the same steps with this project's rules.

1. `superpowers:brainstorming`: turns the idea into a spec you approve, saved in `docs/superpowers/specs/`. `buildstrata:spec-template` adds the acceptance criteria and the other spec sections to it, and `buildstrata:discuss` settles its open points with you, before you approve. A feature with screens also gets a UI spec from `buildstrata:ui-spec` (each screen's design source, layout and states). A change to an API another repo calls starts with its contract: `buildstrata:api-contract` writes it, gets it approved and hands callers a mock and generated clients (`CLAUDE.md`, "API contract"). A feature in an area the project has not worked in starts with `buildstrata:research`: a dated note with sources that the spec links.
2. `superpowers:writing-plans`: turns the approved spec into a plan with one small task per step, saved in `docs/superpowers/plans/`. `buildstrata:plan-check` checks that every acceptance criterion has a task and a test before anything is built, and `buildstrata:estimate` checks the plan's hours against what is left of the phase.
3. `superpowers:subagent-driven-development`: carries out the plan task by task in a git worktree, one commit per task, with `superpowers:test-driven-development` for the tests. The project agents in `.claude/agents/` do the work.
4. `superpowers:verification-before-completion`: proves each acceptance criterion with evidence before anything is called done, saved in `docs/superpowers/verification/`. For screens, `buildstrata:chrome-verify` walks each criterion in the browser as each role, at desktop and phone widths.
5. `superpowers:requesting-code-review`: has the change reviewed before it merges: a draft PR, an AI review, every finding fixed, then a person's review as the review rule in `CLAUDE.md` says.
6. `superpowers:finishing-a-development-branch`: merges or closes the branch and cleans up. Before it, `buildstrata:archive` folds the feature's passed criteria into `docs/system/`, the docs that say how the product behaves now.

In this repo, `/build-feature` walks these steps in order, and the project skills in `.claude/skills/` join them: `requirements-lifecycle` (a requirement's status), `impact-check` (what a change touches), `project-conventions` and `new-adr` (while building), `db-migration` (database changes, in the repo that holds the backend) and `release-check` (before a release).

Bug fixes and small changes (one module, under about a day) take the lite track: a short brainstorm (a short spec, still in `docs/superpowers/specs/`; the PR description links it), a short plan, tests, verification, then finish.

## Project documents

- `docs/REQUIREMENTS.md`: requirements by ID, with their status. The documents the project started from are in `docs/requirements/source/`.
- `docs/adr/`: architecture decisions, one numbered file each.
- `docs/system/`: how the system works now.
- `docs/estimation/`: the estimate and the log of changes to it.
- `docs/superpowers/`: specs, plans, research and verification notes for each feature.
- `project-profile.yaml`: the answers this repo was generated from.

## Infrastructure (Terraform, AWS)

This repo holds the infrastructure as code (F1 Terraform): one root module for every environment (dev staging production), with what differs in `env/<env>.tfvars` and where each state lives in `env/<env>.s3.tfbackend`. Every environment runs the same code, and each has its own state and its own CI role.

What it creates in ap-south-1 (F9 India):

- a VPC over two availability zones (public, private and database subnets);
- an ECR repository with immutable tags, for the app image;
- F3 Containers (ECS Fargate / Cloud Run / ACA): a load balancer and one ECS Fargate service (`compute-ecs-fargate.tf`);
- D3 PostgreSQL: one RDS instance reachable only from the app; RDS keeps the password in Secrets Manager (`database.tf`);
- K4: 7 days of backups with point-in-time restore. `docs/runbooks/restore.md` has the restore steps;
- F7 AWS Secrets Manager: one empty secret per app and name in `app_secret_names`; a person sets each value, so none is in git or in the state (`secrets.tf`). On ECS each task reads only its own app's secrets; on EC2 the server reads them all, so the apps there share one trust boundary, and their containers cannot use the server's role (hop limit 1): an app that calls AWS needs credentials of its own;
- F14: logs kept 30 days (`logging.tf`);
- F15: a monthly budget with alerts at 80% and 100% (`budget.tf`);
- `bootstrap/`: the state bucket and the identities GitHub Actions signs in with (OIDC, no stored keys).

### First day

1. Install Terraform 1.17.3 and TFLint 0.66.0 (`make setup` checks them); `mise install` reads the repo's `mise.toml`.
2. Check that `.terraform.lock.hcl` and `bootstrap/.terraform.lock.hcl` are committed: CI and every machine then use the same provider builds. The bootstrap made them in the first commit when Terraform and the network were there; if they are missing, run `make lock` and commit both (a lock file records the checksums of the provider downloads, so it is made, not written; `make check` writes them too, as new files, until they are committed).
3. Once per account, an admin runs the bootstrap: `./bootstrap/README.md`.
4. `make plan ENV=dev`, read the plan, then `make apply ENV=dev`. The app's container answers /healthz on port 8000.
5. Once per account, in the Billing console, activate `Environment` as a cost allocation tag (Cost allocation tags, user-defined). Until then the budget in `budget.tf` matches no cost and never alerts; AWS lists a tag there only after a resource carries it, up to a day after the first apply.

### Commands

`ENV` picks the environment (dev by default); `TF=tofu` runs the other engine. `make help` lists them all.

| Command | What it does |
|---|---|
| `make plan ENV=staging` | Plans staging's changes into `staging.tfplan` |
| `make apply ENV=staging` | Applies that plan file, nothing else |
| `make check` | Format, validate, TFLint and Trivy, as CI does |
| `make lock` | Refreshes `.terraform.lock.hcl` for Linux and Mac after a provider change |
| `make destroy ENV=dev` | Destroys an environment; it refuses production |

CI (`.github/workflows/infra.yml`) checks every pull request without credentials, plans the non-prod environments on a pull request once the bootstrap's variables are set (prod only after the merge, behind its environment's rules, because a pull request runs its own code), applies dev staging on a merge to main and prod on a `v*` tag, behind the `prod` environment's protection rules.

Terraform is under the Business Source License 1.1: building and running your own or a client's product is allowed; offering Terraform itself as a competing hosted service is not. The code here is plain HCL, so OpenTofu (MPL-2.0) is a drop-in choice: run with `TF=tofu`.

### Not generated yet

- TODO: not created here: the message broker or queue (B5 AWS SQS/SNS). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the cache (a managed Redis or Valkey) (D5 Redis / Valkey). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the sign-in service (the Cognito user pool, or a server for Keycloak) (D7 AWS Cognito). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the background workers and the scheduler (the server runs only the apps' web processes) (D8 Celery + Beat). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the bucket for uploads (D10 S3). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the email sending identity (domain, DKIM) and its sending rights (D12 AWS SES). Add it by hand, or record in an ADR why it is not needed.
- TODO: not created here: the bucket and the CDN for static and generated files (D13 S3 + CloudFront CDN). Add it by hand, or record in an ADR why it is not needed.
- TODO: the app reads `DATABASE_URL`; build it from the database settings the compute file passes, or read those directly.
- TODO: list each app's secrets under its name in `app_secret_names` (one per secret in that app's `.env.example`), then set each value by hand.
- TODO: DNS and the certificate (A16, `dns.tf`): set `domain_name` once the domain is owned, and uncomment the resources.
- TODO: uptime checks and alerts on /healthz (K3): the monitoring ADR (F8) picks the tool.
- TODO: the budget amount in each `env/<env>.tfvars` (from the estimate) and the alert emails; no budget exists while `budget_alert_emails` is empty.
- TODO: the apply roles in `bootstrap/` allow only the services this starter uses; widen them per service as you add resources (never AdministratorAccess). One AWS account per environment (AWS Organizations) isolates them further.

## Pull request review

Claude reviews every ready pull request (`.github/workflows/claude-review.yml`). Turn it on once: install the Claude GitHub App (`/install-github-app` in Claude Code) and add the repository secret `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`. Until then the review is skipped. It is not a required check: pull requests from forks get no review.

## Licence

This repo has no `LICENSE` file: the licence is the owner's decision. Add a `LICENSE` file at the repo root when it is made, and say which licence it is here.

## Not generated yet

- The Standard allowlist in `.claude/settings.json` is empty: this repo has `make lint` and `make check` (the Terraform checks, above), and Claude asks before it runs them. Add `"Bash(make lint)"` there to let it lint without asking; `make check` also formats files.
