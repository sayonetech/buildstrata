---
name: release-check
description: Use when preparing, tagging or deploying a release to staging or production, or when asked whether something is ready to ship.
---

# Release check

Go through every line before a release, and write the result in the release PR or the release notes. Each tick needs evidence (a CI run, a link, a command's output), not memory. A line that cannot be ticked stops the release: say which line and why, and ask the tech lead.

## Before

- [ ] Every requirement in this release is marked completed (`requirements-lifecycle`) and has a verification note in `docs/superpowers/verification/`.
- [ ] CI is green on the exact commit being released.
- [ ] Every change meets the definition of done: Acceptance criteria pass, tests added, docs + CHANGELOG updated, browser check passed, issue linked.
- [ ] No review or security finding marked must-fix is open.
- [ ] Database changes followed `db-migration` (in the repo that holds the backend): expand then contract, and a backup exists.
- [ ] API changes follow the versioning rule: Version in the URL (/v1) + 6-month deprecation notice before breaking changes.

## Version and notes

- [ ] Versions and release notes: Semantic version tags + generated CHANGELOG.
- [ ] The version bump fits the changes: breaking is major, a feature minor, a fix patch.
- [ ] `CHANGELOG.md` and the release notes describe what changed for users, not commit messages.

## Deploy

- [ ] Deploy flow: Merge to main deploys staging; release tag deploys prod. Follow it as written; no manual shortcut.
- [ ] Rollback: Redeploy the previous image in one step; migrations stay backward compatible (expand, then contract). Name the version to roll back to before deploying.
- [ ] The runbooks in `docs/runbooks/` match this release.
- [ ] After the deploy, a smoke test on the target environment passed; write down what was checked.

"It's a small release", "we did this last week" and "CI was green yesterday" are not evidence. Run the check.
