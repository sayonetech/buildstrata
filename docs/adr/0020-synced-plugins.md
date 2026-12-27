# 0020. A plugin synced from a Claude account counts as installed

Status: Accepted

Date: 2026-12-27

## Context

In the group 1 walkthrough (issue #76), on a machine signed in to claude.ai, doctor called 12 plugins "not installed" although some of them loaded: they were synced from the account (`scope: "synced"`, ids like `shepherd@synced`). doctor and install looked only at user scope. Research: [docs/research/2026-12-27-synced-plugins.md](../research/2026-12-27-synced-plugins.md).

## Decision

1. **doctor**: a plan plugin with no user-scope copy, but a synced copy of the same name that is turned on, is ✅ "synced from your Claude account, version X". It gets no "is current" line: the sync updates it.
2. **install**: such a plugin is not installed again. The report lists it under "From your Claude account", and the JSON report under `synced`.
3. A synced copy that is turned off counts as missing: install installs the marketplace copy as before. One the organization requires (`requiredByOrganization`) loads even when turned off, so it counts as there.

## Options considered

- **Install the marketplace copy anyway** (runner-up). It would load in place of the synced one (Claude Code's name-conflict rule), with a known version, but every signed-in machine would show a conflict in `/plugin`, against what the account chose.
- **Count it as there but still pin it**: the same conflict, for no gain.

## Consequences

- On a signed-in machine, doctor and install agree with what loads, and nothing loads twice.
- The version of a synced plugin is the account's, often `unknown`; Buildstrata does not pin it. A synced plugin with the same name as a plan plugin is taken to be that plugin: the list gives no marketplace to compare.
