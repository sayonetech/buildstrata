# One-time GitHub setup

Do these once, in order, when the public repository is created. The files in this repo assume them.

## 1. Before the first public push

- [ ] Move `internal/` to a private repository (or keep it in your drive). It is gitignored here.
- [ ] Run the `oss-hygiene-auditor` agent and `scripts/check.sh`.
- [ ] Start the public repository from a **fresh history** (squash the local history into one signed-off initial commit) so nothing removed earlier is still in git.
- [x] Trademark check on the name: cleared, confirmed by the maintainer on 2026-12-31 (see roadmap release blockers).

## 2. Organization and repository

- [x] Repository: `sayonetech/buildstrata` (the files already use it).
- [ ] When a second maintainer joins: create the team `@sayonetech/buildstrata-maintainers` and point CODEOWNERS at it (today it names @renjithraj2005).
- [ ] Create the public repository `buildstrata`, push `main`.
- [ ] Settings → General:
  - Features: enable **Issues** and **Discussions**; disable Wiki and Projects unless you use them.
  - Pull requests: allow **squash merging** only; default commit message "Pull request title"; enable "Always suggest updating pull request branches" and **auto-delete head branches**.
- [ ] Settings → Actions → General: "Allow GitHub Actions to create and approve pull requests" **on** (release-please needs it); workflow permissions **read-only** by default.

## 3. Branch ruleset for `main`

Settings → Rules → Rulesets → New branch ruleset, target `main`:

- [ ] Restrict deletions; block force pushes.
- [ ] Require a pull request: 1 approval, dismiss stale approvals, require review from Code Owners, require conversation resolution.
- [ ] Require status checks: `Repository checks`, `Claude Code plugin validation`, `Conventional Commit title`, `DCO sign-off`; require branches to be up to date.
- [ ] Bypass list: none (or repository admins for emergencies only).

## 4. Security

Settings → Code security:

- [ ] Private vulnerability reporting: **on** (SECURITY.md links to it).
- [ ] Dependabot alerts and security updates: on (version updates come from `.github/dependabot.yml`).
- [ ] Secret scanning and **push protection**: on.

## 5. Claude review on pull requests

- [ ] Run `claude setup-token` on a maintainer's machine (Claude Pro or Max plan) and save the token as the repository secret **`CLAUDE_CODE_OAUTH_TOKEN`** (Settings → Secrets and variables → Actions). Without it `claude-review.yml` fails and posts nothing.
- [ ] Install the Claude GitHub App on the repository (https://github.com/apps/claude) so the review can comment.
- [ ] Fork PRs are not reviewed automatically (no secrets on fork runs); review those by hand.

## 6. Community

- [ ] Discussions categories: Q&A, Ideas, Show and tell, Announcements.
- [ ] Labels used by the issue forms: `bug`, `enhancement`, `documentation`, `install-set`, `stack-pack`, `needs-triage`, plus `good first issue` and `help wanted`.
- [ ] Repository description: "Built layer by layer. Spec-driven project bootstrap for Claude Code." Topics: `claude-code`, `claude-code-plugin`, `spec-driven-development`, `project-bootstrap`.
- [ ] Optional: submit the plugin to the official Claude Code plugin directory (`claude plugin validate . --profile` shows what it would refuse; it currently wants a 512-2048 px square icon at `.claude-plugin/icon.png`).
