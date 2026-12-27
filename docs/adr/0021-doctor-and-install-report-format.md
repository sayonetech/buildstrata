# 0021. doctor and install reports: next step first, a meter, the person's steps as a checklist

Status: Accepted

Date: 2026-12-27

## Context

In the group 1 walkthrough, doctor's and install's reports were lists the person had to read to the end to know what to do. Install told the person to restart Claude Code when `/reload-plugins` was enough, passed Claude Code's raw "userConfig option not yet set" message through, and left loading the plugins as a sentence at the bottom. The maintainer compared three samples for each report in a browser and picked "next step and a meter" for doctor and "checklist and meter, like doctor" for install. What loads without a restart: [docs/research/2026-12-27-reload-and-plugin-settings.md](../research/2026-12-27-reload-and-plugin-settings.md).

## Decision

1. **doctor** prints the next step first (the one fix for every ❌, or a numbered list), a Ready meter (in place out of what should be; 🟡 and ⚪ never count against it), one row per area, then the details. The meter is full only when nothing is left.
2. **install** prints how many steps are left for the person, a Set up meter (done out of this run's items plus the person's steps), the person's steps as a ☐ checklist, one row per kind, then the optional steps and the names.
3. **Loading**: when a plugin was installed, the first step is `/reload-plugins` (with `--force` if it says it would reset the cache), with no restart. New skills need no step. A new MCP server added with `claude mcp add` gets a check in `/mcp`, with a restart only if it is missing.
4. **Plugin settings**: Claude Code's "N userConfig option(s) not yet set" becomes "needs N setting(s): run /plugin configure <plugin> and restart Claude Code if it says the setting applies on restart". Anything else in the message is kept whole as its own step (#51).
5. Both scripts print the report themselves; the skills show it as it is. `--json` stays the machine-readable form: doctor's keeps its shape, and install's gains `synced` (ADR 0020).

## Options considered

- **doctor**: today's ✅ rows with grouped ❌ (option 0), rows with counts (A), a to-do list (C). B won: the next step is the first thing read, and the meter tells at a glance how far the machine is.
- **install**: your steps first (A), steps grouped by when they matter (C). The checklist with a meter won: it reads like doctor's report.

## Consequences

- A person sees what to do first in both reports, and is not asked to restart when a reload is enough.
- The meters count units (each skill of a group, each plugin), so a check that covers several things moves the meter by several.
- Some advice depends on Claude Code behaviour the docs leave open (a setting saved in-session, `claude mcp add` mid-session); the steps are worded to hold either way, and the research note lists what is not verified.
