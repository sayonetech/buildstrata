# Releasing

Releases are automated with [release-please](https://github.com/googleapis/release-please-action). Nobody edits version numbers or CHANGELOG.md by hand.

## How a release happens

1. Pull requests are squash-merged into `main` with Conventional Commit titles.
2. On every push to `main`, release-please updates one open **release PR** ("chore(main): release X.Y.Z") with the next version and the changelog.
3. When a maintainer merges the release PR, release-please:
   - sets the version in `.claude-plugin/plugin.json`, both version fields in `.claude-plugin/marketplace.json`, and `.release-please-manifest.json`;
   - updates `CHANGELOG.md`;
   - tags `vX.Y.Z` and creates the GitHub release.

Claude Code users receive the new version because the plugin version changed: Claude Code only updates a plugin when its version string changes, which is why the version must never be bumped by hand in only one file.

## Version numbers

[SemVer](https://semver.org/), driven by commit types:

| Commit | Before 1.0 | From 1.0 |
|---|---|---|
| `fix:` | patch | patch |
| `feat:` | minor | minor |
| `feat!:` or `BREAKING CHANGE:` footer | minor (`bump-minor-pre-major`) | major |

A breaking change is anything that breaks an existing `project-profile.yaml`, a generated repo on update, a question id, or a documented command.

## Release notes

release-please builds `CHANGELOG.md` and the GitHub release from the squash-merged PR titles. Before merging the release PR, edit its body (the section for this version) so it reads as release notes for users:

- **Lead paragraph**: what this release does for you, biggest change first.
- **One `###` section per skill or area** (`### Architect`, `### Setup`, `### Generated repos`); small tooling fixes go under `### Maintenance` at the end.
- **One bullet per change**: start with a bold sentence saying what works now, then what was wrong and why. End with credits and numbers: `Thanks @someone for the report. (#12, #15)`.
- **Evidence when you have it**: if an eval measured the change, give the numbers ("proposed 4 stacks in 4 languages in 3 of 3 runs; before, 1 of 3").
- **Voice**: active ("We rebuilt the architect skill"), plain words, written for people using Buildstrata, not for maintainers.

Because the plugin and its marketplace live in one repo, there is no separate marketplace bump to forget: the release PR updates both manifests.

## Before merging a release PR

- [ ] CI is green on the release PR.
- [ ] `oss-hygiene-auditor` agent run: no private data, licenses checked, nothing vendored.
- [ ] Skills changed since the last release were scenario-tested.
- [ ] The open `pins-behind` issue, if any, is dealt with: the monthly `pins.yml` run lists what the two scripts below report (ADR 0031).
- [ ] `scripts/pin-base-images.py --check` reports no moved pins (ADR 0011). If some moved, run it without `--check` in a PR of its own, and merge that PR first, once the stack-packs smoke is green.
- [ ] `scripts/pin-cli-versions.py --check` reports no moved pins (ADR 0017). If some moved, run it without `--check`, then `scripts/build_install_set.py`, in a PR of its own.
- [ ] claude-mem's pinned installer version in `defaults/plugins.yaml` (item 70, ADR 0019) is its latest release (`npm view claude-mem version`); the pin script does not cover it.
- [ ] The release notes follow the section above.
- [ ] The issues this release fixes are listed, one `Fixes #N` per line.
- [ ] Squash-merged as `chore(main): release X.Y.Z` (keep release-please's title).

## After the merge: verify

- `git ls-remote --tags origin vX.Y.Z` shows the tag, and `gh release view vX.Y.Z` shows the notes, marked Latest.
- `.claude-plugin/plugin.json`, both versions in `.claude-plugin/marketplace.json` and `.release-please-manifest.json` say `X.Y.Z` (`scripts/check.sh` fails if the manifests differ).
- In a clean Claude Code session: `/plugin marketplace update buildstrata`, then `/plugin` lists `X.Y.Z`.
- The issues listed in the release PR are closed.

## If something goes wrong

- **Bad release on the marketplace**: fix forward. Merge a `fix:` and release again; users get the next version.
- **Release PR stuck**: run the `Release` workflow manually (Actions → Release → Run workflow).

## Never

- Delete, move or force-push a tag. A broken release is fixed by the next patch release.
- Bump a version or edit `CHANGELOG.md` by hand.

*This process borrows its release-notes guidance and verify list from Superpowers' `docs/releasing.md` (MIT); see ACKNOWLEDGMENTS.md.*
