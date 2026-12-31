# SlotWise

Appointment booking for a chain of 12 small clinics: patients book on a web portal or mobile app, front desk and doctors use a staff dashboard.

<!-- buildstrata:prose product: Two or three short paragraphs from docs/requirements: who uses the product, the main flows, and what is out of scope in this phase. Name the user roles. -->
<!-- /buildstrata:prose -->

## Stack

The whole project, across its repos (every repo carries this file):

- Architecture: Modular monolith (API) + separate SPA
- Repos: Multi-repo (FE, BE, mobile, infra)
- Backend: FastAPI on Python
- Data: PostgreSQL, SQLAlchemy, cache Redis / Valkey
- Authentication: AWS Cognito
- Web: Next.js (React), TypeScript, shadcn/ui + Tailwind
- Mobile: Flutter, iOS + Android, state with Riverpod
- Infrastructure: Terraform on AWS, Containers (ECS Fargate / Cloud Run / ACA)
- Environments: dev + staging + prod

## Commands

- `make setup`: first-time setup of this repo (tools, git hooks, Buildstrata plugins).
- `make dev`: run the app.
- `make test`: run the tests.
- `make coverage`: run the tests with coverage; it fails below 85% of `**/services.py`, `**/services/**/*.py`, `**/domain/**/*.py`, as CI does.
- `make lint`: lint.
- `make format`: format the code.
- `make typecheck`: check types.
- Every command people need (run, test, lint, build) goes into the `Makefile` and into this list. Claude can only run what is written down.

## How we work

- Features take the full flow in README.md, "How we build a feature". Bug fixes and small changes (one module, under about a day) take the lite track: short brainstorm, short plan, tests, verification.
- Tests: TDD for core/business logic only. Backend coverage: 85% on business logic.
- Coverage: the gate measures only `**/services.py`, `**/services/**/*.py`, `**/domain/**/*.py`, so put the logic its target names there.
- Review: Claude review + 1 human approval.
- Tracker: GitHub Issues. Put the requirement ID in every issue and PR.
- Compliance: DPDP Act (India). These settings are a starting point. They do not make your product compliant and are not legal advice.
- AI tools and client data: None of the client's production data; secrets always blocked.
- Definition of done: Acceptance criteria pass, tests added, docs + CHANGELOG updated, browser check passed, issue linked.
- Rule for changed requirements: Stop and ask for a revised estimate before planning the changed work. Log the change in `docs/estimation/changes.md`.
- Migrations: expand, then contract. A release never removes or renames what the release before it reads; drop it in a later release. Rollback redeploys the previous image and never runs a down-migration.
- `project-profile.yaml` records the answers this repo was generated from. Do not edit the copy here; change the workspace copy and re-run bootstrap.

## API contract

- `openapi.json` is the API contract that the web and mobile apps read: change it in the same pull request as the API (the command is in `docs/stack-conventions.md`), and announce each change in `CHANGELOG-api.md`.
- Versioning (D15): Version in the URL (/v1) + 6-month deprecation notice before breaking changes. The version is in the path: this project's API is version 1 (`/api/v1`). A breaking change (a field, path or parameter removed or renamed, a new required input, a changed type or status code) goes into a new version, and the old one keeps working for six months after the change is announced.

## Where things live

- `ROADMAP.md`: phases, hours and milestones. `STATE.md`: where we are and the next step.
- `docs/REQUIREMENTS.md`: requirements by ID, with their status. `docs/adr/`: decisions. `docs/system/`: how the system works now.
- `docs/superpowers/`: specs, plans, research and verification notes for each feature.
- `.claude/skills/`: this project's conventions and checklists. Read the one that matches the task before you start.
