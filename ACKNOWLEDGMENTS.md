# Acknowledgments

Buildstrata is a configurator: much of what it sets up is other people's excellent open source work. It does not vendor those skills or plugins: the installer fetches each project from its own source, under its own license. The few files that are adapted into this repository are credited below, with their licences. Thank you to all of them.

## Workflow foundations

| Project | What Buildstrata uses it for | License |
|---|---|---|
| [Superpowers](https://github.com/obra/superpowers) | Brainstorming, planning, subagent execution, TDD, debugging, verification, code review and branch finishing: the base of the feature workflow | MIT |
| [Anthropic official plugins](https://github.com/anthropics/claude-plugins-official) | skill-creator, security-guidance, claude-security, hookify, claude-md-management, claude-code-setup | See each plugin |
| [Anthropic knowledge-work plugins](https://github.com/anthropics/knowledge-work-plugins) | design, engineering (architecture, system design, incident response, deploy checklist) and data skills | See repository |
| [Anthropic skills](https://github.com/anthropics/skills) | deep-research, frontend-design, webapp-testing, document export | See each skill |
| [mattpocock/skills](https://github.com/mattpocock/skills) | retro, PR description shape, handoff, grill-with-docs | MIT |

## Stack pack generators

Each stack pack runs the project's own generator, pinned, after the person agrees. A few files in `stack-packs/` are adapted from the generators' templates; the licence texts and the file list are in [`stack-packs/THIRD_PARTY_NOTICES.md`](stack-packs/THIRD_PARTY_NOTICES.md). Every generated project gets its own `THIRD_PARTY_NOTICES.md` with the entries for the files it received. The mise launcher and the files adapted from Superpowers are in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

| Project | What Buildstrata uses it for | License |
|---|---|---|
| [@nestjs/cli](https://github.com/nestjs/nest-cli) and [@nestjs/schematics](https://github.com/nestjs/schematics) | Starts a NestJS app; its end-to-end test file is adapted | MIT, Copyright (c) 2018-2022 nestjs (schematics) |
| [create-next-app](https://github.com/vercel/next.js/tree/canary/packages/create-next-app) | Starts a Next.js app; its `next.config.ts` is adapted | MIT, Copyright (c) 2025 Vercel, Inc. |

## Ideas we borrowed (not code)

[spec-kit](https://github.com/github/spec-kit), [Kiro specs](https://kiro.dev/docs/specs/), [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD), [OpenSpec](https://github.com/Fission-AI/OpenSpec), [Get Shit Done](https://github.com/gsd-build/get-shit-done) (discuss and UI-spec steps, clickable questions), and [The AI Engineer Mindset](https://www.aihero.dev/the-ai-engineer-mindset).

The `architect` skill's review checks borrow ideas only, with no text copied, from: [gstack](https://github.com/garrytan/gstack) `plan-eng-review` (a failure mode per part, the scope challenge; MIT), [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD) (requirement coverage, a rule per decision, exit cost, AI boundaries; MIT), [spec-kit](https://github.com/github/spec-kit) ("needs clarification" for unknown numbers, the simpler alternative rejected; MIT), [wshobson/agents](https://github.com/wshobson/agents) (C4 context and container diagrams, an ADR index; MIT), [mattpocock/skills](https://github.com/mattpocock/skills) ("design it twice"; MIT), the [C4 model](https://c4model.com) by Simon Brown (CC BY 4.0), Anthropic's [skill-creator](https://github.com/anthropics/claude-plugins-official) (evals run with and without the skill; see the plugin's licence), and Michael Nygard's [ADR format](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions) (Status, Context, Decision, Consequences), which our ADRs extend with Options considered. The comparison is in [`docs/research/2026-12-24-architect-skill-comparison.md`](docs/research/2026-12-24-architect-skill-comparison.md).

The `spec-template` skill borrows ideas only, with no text copied: EARS acceptance criteria from [Kiro specs](https://kiro.dev/docs/specs/), and numbered items and an inline marker for unclear points from [spec-kit](https://github.com/github/spec-kit) (MIT). The comparison is in [`docs/research/2026-12-30-feature-spec-format.md`](docs/research/2026-12-30-feature-spec-format.md).

The `discuss` skill borrows ideas only, with no text copied, from [Get Shit Done](https://github.com/gsd-build/get-shit-done)'s `discuss-phase`: find the gray areas by analysis, skip what earlier decisions settled, and park scope creep for later (MIT).

Four feature-workflow skills borrow ideas only, with no text copied: `plan-check` from spec-kit's `/analyze` and Get Shit Done's plan checker (a plan is checked against the spec before building); `chrome-verify` from [Playwright](https://playwright.dev)'s test agents (a walked flow becomes a test); `archive` from [OpenSpec](https://github.com/Fission-AI/OpenSpec)'s archive step into living specs (MIT); and `ui-spec` from Get Shit Done's UI phase (a design contract per screen before planning). `using-buildstrata` and its SessionStart hook follow the way [Superpowers](https://github.com/obra/superpowers) injects `using-superpowers` at session start (MIT; no code copied). `research` uses the note format of this repo's own `decide` skill; `api-contract` runs [Prism](https://github.com/stoplightio/prism), [orval](https://github.com/orval-labs/orval), [swagger_parser](https://pub.dev/packages/swagger_parser), [Swift OpenAPI Generator](https://github.com/apple/swift-openapi-generator), [OpenAPI Generator](https://github.com/OpenAPITools/openapi-generator) and [oasdiff](https://github.com/oasdiff/oasdiff) by their pinned commands; none of their code is in this repo (ADR 0052).

## How we run this repository

Our issue and pull request templates, release-notes guidance, skill tests (size limit, no dev files inside skills, trigger tests with `claude -p`) and skill-writing style follow [Superpowers](https://github.com/obra/superpowers) (MIT License, Copyright (c) 2025 Jesse Vincent). Files with adapted text say so in a comment.

## Installed when a project needs them

The full list, with the condition that switches each one on, is in [`defaults/plugins.yaml`](defaults/plugins.yaml). It includes [claude-mem](https://github.com/thedotmack/claude-mem), [Docker skills](https://github.com/docker/skills), [Supabase agent skills](https://github.com/supabase/agent-skills), [Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance), [Context7](https://github.com/upstash/context7), HashiCorp, Microsoft, Shopify, Slack and Atlassian tooling, and more.

Missing a credit or got a license wrong? Please [open an issue](https://github.com/sayonetech/buildstrata/issues/new/choose).
