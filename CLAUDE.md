# Buildstrata

*Built layer by layer.* An open source Claude Code plugin (Apache-2.0) that sets up a new project the same way every time. It asks a technical questionnaire, proposes an architecture, generates the repos with their Claude setup, and runs a spec-driven feature workflow. Think of it as Spring Boot for Claude Code projects: a configurator over many open source skills, plus our own. It targets Claude Code and Anthropic models only in v1; other coding agents come after v1 (see `docs/roadmap.md`, "Platforms"), so keep logic in scripts and data, not in Claude-only features, where that costs nothing.

This repo is both the plugin and its marketplace. We are building **group 1 (setup)** of `docs/roadmap.md`.

## Layout

| Path | What |
|---|---|
| `.claude-plugin/` | `plugin.json` + `marketplace.json` (versions must match) |
| `skills/<name>/SKILL.md` | Plugin skills, invoked as `buildstrata:<name>`. Big tables go in `references/` |
| `data/questionnaire.yaml` | Every question id, its exact option text, default, ask-when. **Single source for option text** |
| `defaults/house-defaults.yaml` | Every house default and starting point. **The one place another team edits** |
| `defaults/plugins.yaml` | What the `install` skill puts on a machine, and when |
| `agents/catalog.yaml` | Subagents generated into user projects (not this repo's agents) |
| `examples/` | Invented sample projects (the bootstrap demo and the group 1 trial); a test keeps them equal to the bootstrap fixtures |
| `stack-packs/`, `templates/`, `hooks/` | Generator inputs and the plugin's own hooks (build steps 2-3) |
| `docs/workflow.md`, `docs/roadmap.md`, `docs/adr/`, `docs/research/` | How the flow works, build order, decisions, research notes |
| `internal/` | Optional local notes, gitignored. Never referenced from public files |

## Commands

- `scripts/check.sh` — all checks (manifests, skill frontmatter, links, question ids, defaults vs options, privacy). Run before every commit.
- `scripts/check.sh --privacy-only <files>` — the privacy scan alone.
- Try a skill locally: `claude --plugin-dir .` then `/buildstrata:<skill>` in an empty folder.

## Rules

- **Decisions need research.** Any choice of tool, plugin, default, format or distribution goes through the `decide` skill: research note in `docs/research/` with dated sources, then an ADR. No defaults from memory.
- **Never vendor third-party skills or plugins.** Reference them in `defaults/plugins.yaml`; the `install` skill installs them from upstream. If we adapt a file, keep its licence and credit it.
- **Nothing private.** Buildstrata is developed by SayOne Technologies (credited in NOTICE, README, manifests). Beyond that credit: no client, internal project or people names, internal links, emails or keys. The privacy hook blocks them; `internal/private-terms.txt` holds the terms.
- **Option text is copied, never paraphrased.** Skills cite ids (`D2`, `F3`) and point to `data/questionnaire.yaml`. Defaults live only in `defaults/house-defaults.yaml`.
- **No favoured stack.** Do not add a default to a question listed under `no_default`.
- **Skills:** frontmatter `name` = folder, `description` starts with "Use when" and states triggers, not a summary. Keep SKILL.md lean; move tables to `references/`. Questions use AskUserQuestion (max 4 options, "Other" is automatic). Build and test skills with `superpowers:writing-skills` / `skill-creator` (pressure-test before calling one done).
- **Compose, never fork.** Where the workflow uses Superpowers skills, ours hook in before/after them (see `docs/workflow.md`); we never edit or copy them.
- Use only Buildstrata names (`buildstrata:*` skills).

## Reference projects (study before designing)

Before writing a skill, hook or flow, look at how these solved the same problem, and borrow ideas (never code without keeping its licence and crediting it in ACKNOWLEDGMENTS.md):

| Project | Look at it for |
|---|---|
| [obra/superpowers](https://github.com/obra/superpowers) (installed: `~/.claude/plugins/cache/*/superpowers/`) | Plugin layout, SessionStart injection, skill style, writing-skills testing |
| [gsd-build/get-shit-done](https://github.com/gsd-build/get-shit-done) (`gsd-*` skills if installed) | Discuss and UI-spec steps, STATE.md / ROADMAP.md, clickable question style |
| [github/spec-kit](https://github.com/github/spec-kit) | Constitution, spec / plan / tasks templates, clarify and analyze |
| [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec) | Change folders archived into living specs |
| [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | Role-based agent personas |
| [Kiro specs](https://kiro.dev/docs/specs/) | EARS acceptance criteria |
| [mattpocock/skills](https://github.com/mattpocock/skills) | retro, pr, handoff, grill-with-docs |
| [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official) | skill-creator (evals, description tuning), plugin-dev, hookify |
| [shanraisshan/claude-code-best-practice](https://github.com/shanraisshan/claude-code-best-practice) | Checklist for CLAUDE.md, hooks and settings templates |

## Workflow for changes here

- Commits: Conventional Commits, always signed off (`git commit -s`, DCO). Never edit versions or CHANGELOG.md; release-please does (docs/maintainers/releasing.md).

Superpowers flow: brainstorming → writing-plans → TDD where code exists → verification-before-completion. Before a PR: `scripts/check.sh`, the `skill-reviewer` agent on changed skills, and `oss-hygiene-auditor` before any release. Conventional Commits.
