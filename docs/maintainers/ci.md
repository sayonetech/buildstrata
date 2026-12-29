# CI on GitHub Actions

Everything runs on GitHub: checks, releases and supply-chain scoring. All actions are pinned to a commit SHA (with the version in a comment). CI-only npm tools, such as the Claude Code CLI used for plugin validation and the Lefthook that the commit test runs, are pinned in [`.github/ci-tools/package-lock.json`](../../.github/ci-tools/package-lock.json) and installed with `npm ci`. Dependabot bumps both weekly.

| Workflow | Runs on | Jobs | Required for merge |
|---|---|---|---|
| [`ci.yml`](../../.github/workflows/ci.yml) | PRs, pushes to `main`, merge queue | **Repository checks**: `scripts/check.sh` (manifests, skill frontmatter, links, question ids, defaults vs options, privacy scan) and `shellcheck`. **Claude Code plugin validation**: `claude plugin validate .` | Yes, both |
| [`pr-checks.yml`](../../.github/workflows/pr-checks.yml) | PRs | **Conventional Commit title** (we squash-merge, so the title becomes the commit). **DCO sign-off** on every commit; bot commits are exempt | Yes, both |
| [`claude-review.yml`](../../.github/workflows/claude-review.yml) | Pull request opened, marked ready or reopened (not drafts, not forks) | Claude reviews the PR with Superpowers' `requesting-code-review` skill and posts inline comments for Critical and Important issues plus one summary. A setup step with no Claude secret gathers the diff; Claude gets read-only tools and the comment tools, no shell. Advice only: it never approves or pushes. Needs the `CLAUDE_CODE_OAUTH_TOKEN` secret |
| [`stack-packs.yml`](../../.github/workflows/stack-packs.yml) | Weekly, by hand, and PRs that change `stack-packs/**`, the scripts that load and run a pack, the smoke test or the workflow | **Smoke test** per stack pack (see [below](#stack-pack-smoke-tests)) | No |
| [`release.yml`](../../.github/workflows/release.yml) | Pushes to `main` | release-please (see [releasing.md](releasing.md)) | No |
| [`pins.yml`](../../.github/workflows/pins.yml) | Monthly (the 2nd), by hand | **Pins that moved**: runs `scripts/pin-base-images.py --check` and `scripts/pin-cli-versions.py --check` and keeps one issue, labelled `pins-behind`, that lists what moved (ADR 0031). Changes no file | No |
| [`scorecard.yml`](../../.github/workflows/scorecard.yml) | Pushes to `main`, weekly | OpenSSF Scorecard; results in the Security tab | No |

A scheduled workflow stops by itself: GitHub turns off `schedule` triggers in a public repository after 60 days without activity. If `stack-packs.yml`, `scorecard.yml` or `pins.yml` has not run for a while, turn it back on in the Actions tab.

## Running the same checks locally

```bash
scripts/check.sh
claude plugin validate .
shellcheck scripts/*.sh .claude/hooks/*.sh
```

The contributor hooks in `.claude/settings.json` run `scripts/check.sh` while you work in Claude Code.

## Stack pack smoke tests

`tests/stackpacks/smoke.py <pack-id>` generates a project from a pack in a temp folder, installs it, runs its first test, then the pack's lint, format check (`git diff --exit-code` after the formatter), type check and build where the pack sets them, starts it and calls the health route. A pack with an `e2e` command (Next.js, React + Vite) also gets Chromium's headless shell installed and runs its Playwright smoke. These are the commands the generated CI runs. The workflow runs it for every pack, with `--docker-build`: it also runs `docker build` on the generated Dockerfile; and with `--scan`: it runs the generated security job's scanners on the starter (OSV-Scanner, Semgrep, and govulncheck for Go; ADR 0010), so a starter that fails them fails here first. A template pack (Go, Rust) has no generator to run; its image is also run until its `HEALTHCHECK` reports healthy, and `docker stop` must end it within 10 seconds.

- **Needs:** the network, and the pack's toolchain at its floor: uv for every pack (it runs the script, and is also the FastAPI and Django toolchain); Node and pnpm for NestJS, Next.js and React + Vite; Ruby for Rails; a JDK for Spring Boot; Go and golangci-lint for Go; rustup with clippy and rustfmt for Rust. With `--scan`, an OSV-Scanner binary (`$OSV_SCANNER` or on PATH). Docker is needed for `--docker-build`, and for Rails in any case: its app runs against a Postgres container that the test starts and stops. No secrets.
- **Trust:** on a pull request that touches the paths above, it runs networked third-party generators and dependencies, and the pull request's own code. Its token is read-only (`contents: read`) and it gets no secrets.
- **Why not on every PR:** it downloads and runs the pinned third-party generators and dependencies. That is slow, and it can fail because of a change upstream that the PR did not make.
- **Weekly run:** finds those upstream breaks.
- **Locally:** `uv run --no-project --with pyyaml python3 tests/stackpacks/smoke.py fastapi` (the script needs PyYAML). It is not part of `tests/run.sh`.

## Adding a check

1. Prefer adding it to `scripts/check.py`, so it runs locally, in the hooks and in CI the same way.
2. If it needs its own job, add it to `ci.yml`, pin any new action by SHA, keep `permissions` minimal, and set `persist-credentials: false` on checkout.
3. Add the job to the required checks in the branch ruleset ([repo-setup.md](repo-setup.md)).

## Planned

- Skill scenario tests: run each skill headless (`claude -p`) against the sample PRDs in `examples/` and compare the profile it writes. Needs an `ANTHROPIC_API_KEY` secret and runs on a schedule and on `release-please` PRs, not on every PR (cost).
- Install-skill tests on clean macOS, Linux and Windows runners.
