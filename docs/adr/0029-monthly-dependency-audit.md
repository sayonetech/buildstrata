# 0029: A monthly dependency audit in every generated repo keeps one GitHub issue

- Status: Proposed
- Date: 2026-12-27
- Issue: #87
- Research: [docs/research/2026-12-27-dependency-audit.md](../research/2026-12-27-dependency-audit.md)
- Builds on: [0010](0010-ci-security-scans-and-e2e-smoke.md) (the scanners and their pins)

## Context

The generated `ci.yml` scans dependencies on pull requests and pushes only. A project nobody changes never learns of a vulnerability published after its last push, and Renovate or Dependabot propose updates but say nothing about a vulnerability with no fix. The maintainer asked for an audit "that runs every month to see if the packages used have any vulnerability, and files a GitHub issue."

## Decision

1. Every generated repo with a stack pack (a backend, web or mobile repo, or an apps repo) gets `.github/workflows/dependency-audit.yml` when N1 is GitHub Actions, whatever N2 says. An infrastructure-only repo has no packages and gets none. For another N1, the README's "Not generated yet" names the audit.
2. It runs on the 1st of each month and by hand (`workflow_dispatch`), with OSV-Scanner at the version and checksum of `ci.yml`, plus govulncheck in a Go repo. A test keeps the pins equal.
3. It leaves out `--allow-no-lockfiles` and reads the exit code: 0 or 1 is a scan; 128 (no packages) is reported in the run and changes no issue; anything else fails the run and changes no issue. A failed scan never looks clean.
4. One open issue per repo, found by the `dependency-audit` label (created when missing). Findings open or update it; a run with the same findings changes nothing; changed findings update the description and add a comment; a clean scan comments and closes it.
5. A private repo's issue lists each finding: package, version, CVSS score, advisory link, lockfile, and fixed version or "no fix yet". A public repo's issue gives only the count, and the log has no details. The visibility is read at run time.
6. Every severity is reported, as in CI. A risk the team accepts goes in `osv-scanner.toml`, with a reason and an expiry, which CI and the audit both read.
7. The job's token has `contents: read` and `issues: write` only. The issue is on GitHub even when I5 is Linear or Jira: it needs no extra credentials.

## Options considered

- A `schedule` on `ci.yml`: reruns lint, tests and build, and a failed run opens no issue.
- Dependabot alerts alone: faster, but an admin turns them on per repo and they open no issue. The README recommends them as well.
- A scanner per language: rejected in ADR 0010.
- Only findings from a chosen severity up: CI already fails on any, so the audit matches it; a team can accept the rest in `osv-scanner.toml`.

## Consequences

- A quiet project gets an owned issue within a month of a new advisory.
- In a public repo, GitHub turns the schedule off after 60 days without activity; the README says how to turn it back on.
- A repo whose stack has no pack gets no audit yet (it has no generated lockfile); neither does a Go app inside an apps repo get govulncheck, the same gap as `ci.yml`.
- The issue body is regenerated each run; edits to it are overwritten. Discussion belongs in comments.
