# Architecture

Buildstrata is a Claude Code plugin and the marketplace that serves it, in one repo. It has no runtime of its own: everything is skills, data files and hooks that Claude Code loads.

## How a project gets set up

```mermaid
flowchart LR
  Q[data/questionnaire.yaml] --> B[bootstrap skill]
  D[defaults/house-defaults.yaml] --> A
  B --> A[architect skill]
  A --> P[project-profile.yaml<br>docs/architecture.md<br>docs/adr/]
  P --> G[generator<br>stack packs + templates]
  G --> R[the new repos<br>CLAUDE.md, hooks, agents, CI]
  I[defaults/plugins.yaml] --> N[install skill]
  N --> M[developer machine<br>third-party plugins, MCP servers]
```

The **project profile** (`project-profile.yaml` in the user's project) is the contract between steps: every answer with its question id, value and `source` (`user`, `prd`, `architect`, `default`). Later steps read it; none of them re-ask what it holds.

## Where things live

| Path | What | Rule |
|---|---|---|
| `.claude-plugin/` | `plugin.json` and `marketplace.json` | Versions must match; release-please bumps them |
| `skills/<name>/` | Plugin skills, invoked as `buildstrata:<name>` | Only what ships to users: no evals or fixtures here |
| `data/questionnaire.yaml` | Every question id, its exact option text, default and when it is asked | The only place option text is written |
| `defaults/house-defaults.yaml` | Starting points, house defaults, questions with no default | The one file another team edits to make Buildstrata theirs |
| `defaults/plugins.yaml` | What the `install` skill puts on a machine, and when | Third-party work is referenced, never copied |
| `agents/catalog.yaml` | Subagents generated into user projects | Not this repo's own agents (those are in `.claude/agents/`) |
| `stack-packs/`, `templates/`, `hooks/` | Generator inputs and the plugin's hooks | Build steps 2-3 of the [roadmap](../roadmap.md) |
| `tests/` | Static tests, trigger tests, skill evals and fixtures | See [Testing](testing.md) |
| `docs/` | Workflow, roadmap, ADRs, research, these guides | |
| `.claude/` | The setup for working on this repo: privacy hook, `decide` skill, reviewer agents | Not shipped to users |

## Composing with other plugins

Buildstrata's feature workflow ([docs/workflow.md](../workflow.md)) uses third-party skills for brainstorming, planning, TDD and review. Our skills run before or after theirs and pass work along in files. We never edit or copy theirs. If one of them needs to behave differently, propose it upstream.

## Questions and option text

Skills refer to questions by id (`B12`, `F3`) and read the text from `data/questionnaire.yaml`. A skill that writes an answer copies the option text exactly, because later steps and the generator match on it. `scripts/check.sh` fails on an unknown id or a default that is not a real option.
