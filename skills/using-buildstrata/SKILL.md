---
name: using-buildstrata
description: Use when working in a project Buildstrata generated (it has a project-profile.yaml) and a Superpowers step is about to start or has just ended, or when unsure which Buildstrata skill comes next in a feature. Not for setting up a new project (buildstrata:bootstrap).
---

# Using Buildstrata

This project was set up by Buildstrata. Its features follow Superpowers' workflow; Buildstrata adds a skill before or
after some steps. Invoke each by name, when it applies. The project's `build-feature` skill
(`.claude/skills/build-feature/`) has the full flow and this project's rules; follow it. No such skill yet: the
project's setup is not finished; use `buildstrata:bootstrap`.

| Superpowers step | Buildstrata adds | When |
|---|---|---|
| `brainstorming` | `buildstrata:research` | The feature enters an area the project has not worked in (a law, a vendor, a protocol) |
| `brainstorming`, before approval | `buildstrata:spec-template`, then `buildstrata:discuss` | Every spec: criteria and sections, then every `Open:` line settled |
| after the spec is approved | `buildstrata:ui-spec` | The spec's `Touches:` includes UI; approved before planning |
| after the spec is approved | `buildstrata:api-contract` | The feature adds or changes an API another repo or service calls (B4); approved before planning |
| `writing-plans`, after | `buildstrata:plan-check` | Every plan, before it is executed |
| `writing-plans`, after plan-check | `buildstrata:estimate` | Every plan: its phase and hours fit what is left |
| `verification-before-completion`, after tests pass | `buildstrata:chrome-verify` | A UI feature in a web app (C1 = Yes) when H5 says browser checks run per feature |
| `requesting-code-review`, after | `buildstrata:archive` | Every feature, before `finishing-a-development-branch`; it also logs the hours |

## Rules

- Superpowers runs its own steps; Buildstrata never replaces one. When both apply, the order above holds.
- A skill that does not apply (no UI, no API consumer, nothing new to research) is skipped, and you say why in one
  line. Being asked to hurry shortens a step; it does not skip one that applies.
- The project's answers are in `project-profile.yaml`; read them there, never guess.
- A Buildstrata skill that is not installed: do its step by hand as `build-feature` describes, and say so.
