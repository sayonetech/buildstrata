# How should Buildstrata find out, every month, which of its pinned versions moved?
Date: 2026-12-28   Needs: runs monthly and by hand (#88); no new account, app or secret; runs no third-party code with a write token; a check that cannot run never looks like "all current"; one issue a maintainer can own, not one per run; reuses the pin scripts that releasing.md already runs.

Asked for in #88: "when frameworks or packages get updated we should update our code as well... we need a ci for that can run as a schedule every month and can run manually."

## Options

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| A workflow that runs the existing pin scripts with `--check` and keeps one issue (first version, chosen) | `scripts/pin-base-images.py --check` (ADR 0011) and `scripts/pin-cli-versions.py --check` (ADR 0017) already print the pins that moved and exit 1; releasing.md runs them by hand before a release | Ours (Apache-2.0) | Yes |
| Renovate (hosted app or self-hosted action) | Reads manifest files and regex "custom managers"; most pins here are argv in `pack.yaml` or lines in templates, so every pin needs a hand-written regex manager ([custom managers](https://docs.renovatebot.com/modules/manager/regex/), seen 2026-12-28); the hosted app needs installing on the repo | AGPL-3.0 | Yes |
| Dependabot | Covers this repo's root workflows and npm CI tools already; it does not read `pack.yaml` argv or template lines ([supported ecosystems](https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories), seen 2026-12-28) | GitHub service | Yes |
| The full workflow #88 describes: apply updates, regenerate golden files, run every pack's smoke, open a PR | Needs #71 Part 3's script for pack pins, a split between a read-only job that runs new third-party code and a job that opens the PR, and a GitHub App token to edit `.github/workflows` | Ours | - |

## Findings
- `pin-base-images.py` reads digests with `docker buildx imagetools inspect`, which GitHub's `ubuntu-latest` image has; `pin-cli-versions.py` asks the npm, Go proxy, RubyGems and PyPI registries over HTTPS with the standard library. Neither runs third-party code.
- Both scripts exited 1 both for "pins moved" and on an error (an uncaught exception or `SystemExit("message")`), so a workflow could not tell a failed check from moved pins. The first version makes an error exit 2.
- A pull request opened with the workflow's `GITHUB_TOKEN` gets no CI until someone approves it, and that token cannot edit `.github/workflows` ([GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token), seen 2026-12-28). A report-only first version needs neither.
- GitHub disables a scheduled workflow in a public repository after 60 days without activity ([schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), seen 2026-12-28).

## Not verified
- The workflow has not run on GitHub yet; both scripts were run locally.
- Which pins Renovate could cover with regex managers was not tried.

## Recommendation
First version: `.github/workflows/pins.yml`, monthly and `workflow_dispatch`, runs both pin scripts with `--check`, and keeps one issue labelled `pins-behind` that lists what moved and what is not checked yet; it changes no file. Errors exit 2 and fail the run without touching the issue. The automatic pull request, the pack-pin script (#71 Part 3), the generated-project smoke per update and the Renovate question stay open in #88 for the next version. Runner-up: Renovate, which lost for now because most pins are not in files it reads, and it would still need the smoke tests and the template-change issue.
