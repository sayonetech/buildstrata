# 2. Distribute the installer as an npm package (`npx buildstrata`)

Status: Superseded by [ADR 0006](0006-distribute-through-git-only.md)

## Context
The requirements ask for one command that installs everything at user level without questions, is safe to re-run, and works for teammates and CI. They do not say how Buildstrata itself is distributed. Node.js 22+ is already a prerequisite (Modern Web Guidance), and the name `buildstrata` is free on npm.

## Decision (proposed)
- Publish an npm package `buildstrata`. Its CLI is the installer: `npx buildstrata install` adds the marketplace, installs the plugin and the profile's third-party set at user level, and prints the sign-ins that need a person.
- The Claude Code marketplace on GitHub remains the source of the plugin itself; npm carries the installer only.

## Options considered
- Shell script via `curl | bash` (`install.sh` / `install.ps1`): no Node needed, harder to test and to trust.
- Marketplace only: no single command for the non-plugin parts (CLIs, MCP servers, Chrome extension list).
- Publishing skills to a skills registry: possible later for individual skills; does not replace the installer.

## Consequences
- Release must version npm and the plugin together, with npm provenance.
- Open questions are tracked in docs/roadmap.md (versioning, CI, Windows).
