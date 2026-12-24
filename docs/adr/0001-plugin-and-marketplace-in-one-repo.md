# 1. One repo holds the plugin, its marketplace and its data

Status: Proposed

## Context
Buildstrata ships skills, hooks, agent templates, stack packs and the questionnaire. Teams install it at user level. Third-party plugins must be fetched from upstream, never vendored, and pinned so every developer gets the same set. Another team must be able to change the house defaults in one place.

## Decision
- The repo root is a Claude Code plugin (`.claude-plugin/plugin.json`) and a marketplace (`.claude-plugin/marketplace.json`, source `./`), the same layout Superpowers uses.
- Skills are named without a prefix and namespaced by the plugin: `buildstrata:<skill>`.
- Question wording and options live only in `data/questionnaire.yaml`; defaults only in `defaults/house-defaults.yaml`; the install set only in `defaults/plugins.yaml`. Skills cite ids instead of repeating text.

## Options considered
- Separate repos for plugin, marketplace and templates: cleaner releases, but three places to change for one feature.
- Defaults inside each skill: simpler to read, but they drifted already (the draft architect skill and the questionnaire disagreed on five questions).

## Consequences
- `scripts/check.sh` enforces that skills cite valid ids and that defaults are real options.
- Third-party pins go into `marketplace.json` by `url` + `sha` once the install skill exists.
