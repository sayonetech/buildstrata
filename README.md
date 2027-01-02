<div align="center">

# Buildstrata

**Built layer by layer.**

Start new projects the same way, with the setup done for you.

[![CI](https://github.com/sayonetech/buildstrata/actions/workflows/ci.yml/badge.svg)](https://github.com/sayonetech/buildstrata/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

</div>

Buildstrata is a plugin for [Claude Code](https://code.claude.com). You give it your requirements and your estimate. It asks the technical questions they leave open, proposes an architecture, and generates your repositories with everything set up: the Claude Code configuration, CI, docs, decision records and a roadmap. For FastAPI, Django, Rails, Spring Boot, NestJS, Next.js, React + Vite, Go and Rust (Axum), stack packs also start the app and, if your answers ask for it, add its Dockerfile; other stacks start by hand for now. After that, every feature follows the same spec-driven workflow.

It works with Claude Code today. Support for other coding agents is planned after v1 ([roadmap](docs/roadmap.md#platforms)).

> **Early development.** Version 0.x. The architecture assistant, machine setup and check (`install`, `doctor`), the estimate tracking and bootstrap (the full questionnaire and the repo generator, with a demo) are built; the feature workflow and the progress report are not yet; stack packs, which add each stack's app skeleton, are built for FastAPI, Django, Rails, Spring Boot, NestJS, Next.js, React + Vite, Go and Rust (Axum). See the [roadmap](docs/roadmap.md).

## Who this is for

Buildstrata is an open source product for teams that start new projects with Claude Code. [SayOne Technologies](https://www.sayonetech.com) builds it and uses it first on its own projects; nothing in it requires SayOne.

- **To use it**, install the plugin and run it. You do not need to fork anything.
- **For your company's own defaults** (cloud, database, conventions), fork it and edit two files: see [Make it yours](#make-it-yours).
- **To help build it**, send a pull request. Most changes are ordinary ones; only decisions (defaults, tools, file formats, anything hard to undo) go through a decision record, and the maintainers write those. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Install

In Claude Code:

```text
/plugin marketplace add sayonetech/buildstrata
/plugin install buildstrata@buildstrata
```

Restart Claude Code after installing.

Then, once per machine:

```text
/buildstrata:install
```

This installs the plugins and tools Buildstrata works with into your own Claude Code setup (user level, so they work in every project). Language and framework skills (the official ones for your stack, such as Go's language server or the Spring, .NET or Svelte plugins) go only into the project's own repos, so they do not load in your other projects. It asks one question only when the project's programs (Node.js, uv, pnpm...) are missing, installs them after that yes, skips whatever is already installed, and ends with a short list of the sign-ins only you can do. Run it again any time to update.

### Check a machine

```text
/buildstrata:doctor
```

When something does not work, this says what is missing, signed out or too old, and the command that fixes each: plugins, skills, MCP servers that fail to connect, the `gh` and AWS sign-ins, and the versions of Claude Code, Python, PyYAML and git (gh, Node and Java when a tool needs them). It installs, configures and signs in to nothing. What it cannot verify, such as an Azure token or whether a plugin is the newest version, is shown as "Not checked", never as OK.

### Updating

```text
/plugin marketplace update buildstrata
```

Or turn on auto-update for the `buildstrata` marketplace in `/plugin`.

## Try it on a sample project

In any folder, in Claude Code:

```text
/buildstrata:bootstrap demo
```

It copies an invented sample project (SlotWise, a clinic booking app, with its PRD and estimate) into a new `buildstrata-demo` folder, asks you a few real questions (the project type, the repo layout, the web framework and a few that follow from it), takes the rest from prepared answers, shows you what it would create and asks you to approve, then generates the repos there. It installs nothing on your machine and creates nothing on GitHub. It needs git: each generated repo is a local git repository with a first commit. The sample is in [`examples/clinic/`](examples/clinic/).

## Use

### Start a new project

1. Create an empty folder for the project and open Claude Code in it.
2. Put your requirements there (a PRD, a prototype link or an API handoff) and your estimate sheet.
3. Run:

   ```text
   /buildstrata:bootstrap
   ```

Buildstrata reads your documents, pre-fills every answer it can, and asks the rest as clickable questions. You approve the resulting `project-profile.yaml`, and it generates the repositories.

### What to have ready

- Your requirements: a PRD, a requirement doc, or at least notes and tickets.
- A design prototype link, if there is one.
- An API handoff, if a backend already exists or another team builds it.
- An estimate sheet in hours. Setup does not start without it.

### What bootstrap generates

Local git repositories, one per part of the project (backend, web, mobile, infrastructure, or a single repo), each started as a git repo. After the documents are filled in, the skill makes the first commit (`chore: bootstrap from buildstrata`). Every repo gets a `CLAUDE.md`, the `.claude/` setup (settings, hooks, project skills, agents), docs folders, CI, a pull request template and the engineering-practice files your answers call for: CODEOWNERS, `.editorconfig`, dependency updates (Renovate or Dependabot), runbooks and a handover guide. The workspace folder keeps `project-profile.yaml`, the source of truth for all of it. Nothing is pushed anywhere until you say so.

For FastAPI, Django, Rails, Spring Boot, NestJS, Next.js and React + Vite, bootstrap can also start the app. It shows the exact generator commands, which run third-party code from the network, and runs them only after you agree. For Go and Rust (Axum) it writes our own starter instead, so no generator runs. Before that it lists the programs the generators need that are missing (uv, Node.js, pnpm...) and installs them only after one yes. For any other stack, Claude can write a starter for your project only: you see its commands before they run, and its tests, lint and start-up are checked. It is not one of our tested starters, and the README says so. You can also switch to the nearest tested starter, or create the app by hand.

### Re-running or updating a project

Set `status: draft` in the workspace `project-profile.yaml`, run `/buildstrata:bootstrap` again, change the answers there, and approve again; bootstrap then updates the repos. Files you have not touched are rendered again. A file you changed is left alone, and the new version is written beside it as `<file>.buildstrata-new` for you to merge. Requirements files and workspace ADRs are copied once, so a new requirements document or ADR needs a manual copy into each repo. Files that your new answers no longer produce (for example `renovate.json` after you switch to Dependabot) stay on disk and are listed as stale in the report; delete them by hand.

### Get an architecture proposal (available now)

In a folder that holds your PRD:

```text
/buildstrata:architect
```

You can also just ask Claude to *propose the architecture for this PRD*.

It asks a few questions about expected load (you can skip them), your budget and the languages your team knows. Then it shows **one** proposal:

- a diagram, drawn as a system context and as a sequence for the main flow;
- a scored comparison of at least four stacks, each choice with its reason and runner-up;
- a coverage table that maps each PRD feature and number to the part that meets it;
- one likely production failure per part, and what the design does about it;
- where personal data, tenant checks and secrets live;
- the risks, and what would change the decision.

Before you see it, the proposal is challenged for anything over-built or missed, by a separate subagent where one is available. Then you choose:

| Choice | What happens |
|---|---|
| **Accept** | Writes `project-profile.yaml`, `docs/architecture.md` and the first decision records in `docs/adr/`, all as drafts for your tech lead |
| **Edit a part** | Changes that choice and everything that depends on it |
| **Show another option** | Proposes the next-best design and keeps your edits |
| **Discard** | Saves nothing |

No language is favoured: the stack is picked by comparing the whole pool against your project's needs.

### Track the estimate (available now)

```text
/buildstrata:estimate
```

At setup, bootstrap runs it to read your estimate sheet into `docs/estimation/estimate.yaml` and the roadmap, and it asks about anything unclear. After that it watches the hours at three points:

- **A plan is written:** it checks the plan's hours against what is left of its phase.
- **A feature is finished:** it logs the hours you state.
- **Scope changes:** it stops for a revised estimate.

It warns when a phase goes over the M5 limit (20% by default). Run it on its own to see every phase: its estimate, the hours used and left, and its status, added up across the project's repos. Claude never guesses hours into the files; the numbers are always yours.

### Build features (coming)

Each feature moves through the same steps: spec → decisions on gray areas → plan → build with tests → check in a real browser → review → ship. At the end of every step Buildstrata tells you the next one and the exact command. See [how the workflow works](docs/workflow.md).

### Check progress (coming)

```text
/buildstrata:report
```

Shows, in the chat, where each phase stands against the current estimate: tasks done, hours spent, blockers and the next step. Run it when you need it; it reads the project files and the tracker and sends nothing anywhere. Sending it on a schedule to Slack, email or a tracker is planned for later ([#9](https://github.com/sayonetech/buildstrata/issues/9)).

## Make it yours

You can use Buildstrata as it is. A company that wants its own house defaults changes two files:

- [`defaults/house-defaults.yaml`](defaults/house-defaults.yaml): your house defaults (cloud, database, CI, coverage targets, conventions).
- [`data/questionnaire.yaml`](data/questionnaire.yaml): the questions and their options.

Fork the repository, edit them, and point your team at your fork's marketplace.

## Get help

- Questions and ideas: [GitHub Discussions](https://github.com/sayonetech/buildstrata/discussions)
- Bugs: [open an issue](https://github.com/sayonetech/buildstrata/issues/new/choose)
- Security problems: see [SECURITY.md](SECURITY.md)

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md); every commit needs a [DCO sign-off](DCO).

## License

Buildstrata is developed by [SayOne Technologies](https://www.sayonetech.com) and its contributors, and released under the [Apache-2.0](LICENSE) license. Buildstrata stands on the shoulders of many open source projects; see [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).

Buildstrata is an independent project. It is not affiliated with or endorsed by Anthropic.
