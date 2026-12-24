# 6. Distribute through the Git marketplace only; machine setup is a skill

Status: Proposed

Supersedes: [ADR 0002](0002-distribute-installer-through-npm.md)

## Context
ADR 0002 proposed an npm package so that `npx buildstrata install` could set up a machine. Superpowers, the most widely installed Claude Code skills plugin, ships without npm and without CI: every harness installs it from Git (Anthropic's official marketplace, its own marketplace repo, or the repo URL), and a release is a version bump, a tag, a GitHub release and a marketplace version bump ([README](https://github.com/obra/superpowers/blob/main/README.md), [releasing.md](https://github.com/obra/superpowers/blob/main/docs/releasing.md), accessed 2026-12-24; its `package.json` only points other harnesses at the skills and is not published: the npm name `superpowers` belongs to an unrelated package last changed in 2022, [registry](https://registry.npmjs.org/superpowers), accessed 2026-12-24). The maintainer chose the same approach.

## Decision
- Buildstrata is installed only from this repository's marketplace: `/plugin marketplace add sayonetech/buildstrata`, `/plugin install buildstrata@buildstrata`. Later also from Anthropic's official marketplace if accepted.
- Machine setup (the requirement: one run, user level, no questions, safe to re-run) is a skill, `buildstrata:install`, that reads `defaults/plugins.yaml` and runs Claude Code's own commands (`claude plugin marketplace add`, `claude plugin install`, `claude mcp add --scope user`) plus each CLI's official install command, then lists the sign-ins a person must do.
- For teammates and CI, generated repos get a setup script that runs the same `claude plugin` commands non-interactively.
- No npm package, no npm credentials, no publish job.
- Releases stay automated with release-please (ADR 0005), which also removes Superpowers' manual "bump the marketplace" step, since the marketplace lives in this repo.

## Options considered
- npm package with an `npx` CLI (ADR 0002): one more registry, account and supply-chain surface to secure, for a job Claude Code's own CLI can do.
- `curl | bash` script: no Node needed, but harder to trust and test.

## Consequences
- Users need Claude Code installed first; everything else happens inside it.
- The install skill must run correctly on macOS, Linux and Windows; that is its test plan (roadmap step 7).
- The npm name `buildstrata` is not reserved. Reserve it later only if a CLI is ever needed.
