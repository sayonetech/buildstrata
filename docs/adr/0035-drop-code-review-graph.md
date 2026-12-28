# 0035: Drop the code-review-graph MCP server

- Status: Accepted
- Date: 2026-12-28
- Issue: #108 (the install conflict), #102 item 15

## Context

Generated projects installed the community code-review-graph MCP server by default (J8, install item 46). Generated
agents that search code got its tools, and the `impact-check` and `build-feature` skills used its graph tools instead
of grep.

The trials found two problems. The install failed when the person already had another copy (from pipx or pip), with
uv's "Executable already exists" error (#102, #105, #106). The MCP server itself ran `uvx code-review-graph`
unpinned, outside ADR 0017's pins. The graph also has to be built and kept current in each repo before its answers
can be trusted, and `impact-check` already told agents to grep as well, because the graph misses plain text.

## Decision

Buildstrata no longer installs or configures code-review-graph. The maintainer decided this on 2026-12-28.

- J8 ("Code intelligence MCP") is removed from the questionnaire and from the house defaults. J4's default no longer
  lists it.
- Install item 46 is removed from `defaults/plugins.yaml`, and `install-set.json` is rebuilt.
- Generated agents get no graph tools. `impact-check` and `build-feature` use the grep steps they already had for
  J8 = None.

## Consequences

- One fewer tool to install, pin and keep working, and no clash with copies installed by other tools.
- `impact-check` finds callers and tests by name with grep. It can miss uses that never spell the name (re-exports,
  dynamic dispatch); the skill already tells the agent to read each hit, and the code reviewer checks the diff.
- A team that wants a code-intelligence MCP adds it itself (J4 "Other"). This decision drops a default. It does not
  forbid the tool.
- The #108 decision on reporting an older code-review-graph copy is moot.
- ADR 0017's note on the unpinned `uvx code-review-graph` no longer applies.
