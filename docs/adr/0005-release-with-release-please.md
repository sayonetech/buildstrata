# 5. Releases are cut by release-please on GitHub

Status: Proposed

## Context
Everything (CI and release) runs on GitHub. Claude Code users only receive a plugin update when the version string changes, so the versions in plugin.json and marketplace.json must move together. Research: [docs/research/2026-12-24-github-release-ci-and-contribution-license.md](../research/2026-12-24-github-release-ci-and-contribution-license.md).

## Decision
- Conventional Commits, squash merges, PR title checked in CI.
- release-please (manifest mode, `release-type: simple`) keeps a release PR; merging it bumps all version fields, writes CHANGELOG.md, tags and releases.
- Nothing is published to a package registry: users install from the Git marketplace (ADR 0006).
- Dependabot keeps SHA-pinned actions current.

## Options considered
semantic-release (releases on every merge, no review point); Changesets (per-PR change files, more ceremony than we need); manual tags (error-prone, versions drift).

## Consequences
Commit titles become release notes, so reviewers check PR titles. See docs/maintainers/releasing.md.
