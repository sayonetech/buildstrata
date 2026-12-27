# 0031: A monthly report of Buildstrata's pins that moved (first version of #88)

- Status: Proposed
- Date: 2026-12-28
- Issue: #88
- Research: [docs/research/2026-12-28-pin-report.md](../research/2026-12-28-pin-report.md)
- Builds on: [0011](0011-pin-base-images-by-digest.md) (base image digests), [0017](0017-cli-tool-pins.md) (command-line tool pins)

## Context

Buildstrata pins exact versions, and nothing looks for newer ones between releases. `releasing.md` runs two pin scripts by hand before a release. The maintainer asked for a check "that can run as a schedule every month and can run manually."

## Decision

1. `.github/workflows/pins.yml` runs on the 2nd of each month and by hand. It runs `scripts/pin-base-images.py --check` and `scripts/pin-cli-versions.py --check`.
2. Each script exits 0 when every pin is current, 1 when some moved, and 2 when it could not check. An exit of 2 fails the run and changes no issue.
3. One open issue, labelled `pins-behind`, lists what moved, per script, with the command to update it, and names what is not checked yet. The next run updates it when the list changed and closes it when nothing moved.
4. The workflow changes no file and opens no pull request. A maintainer runs the script without `--check` in a pull request of its own, as `releasing.md` says.
5. The job runs only our scripts, with `contents: read` and `issues: write`.

## Options considered

- Renovate: most pins are argv in `pack.yaml` and lines in templates, which it reads only through hand-written regex managers; it would still need the smoke tests and the template-change issue. Left open for the next version.
- Dependabot: already covers the root workflows and npm CI tools; it does not read the rest.
- The full version in #88 (apply, test every pack, open a PR): needs #71 Part 3's pack-pin script and a token that can edit workflows. Next version.

## Consequences

- A maintainer sees moved pins within a month instead of at the next release.
- Pack pins, language versions, the Rust starter's `Cargo.lock` and the action and scanner pins in `templates/` are not checked yet; the issue says so on every run.
- In a public repo GitHub turns the schedule off after 60 days without activity; `docs/maintainers/ci.md` says so.
