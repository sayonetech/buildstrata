# api-contract eval notes

Fixture `owner`: the API repo of an invented booking project (B4 REST, D15 version in the URL, H6 schema
validation), with `openapi.yaml` at 1.2.0, `CHANGELOG-api.md` and an approved cancel-booking spec that touches the
API but has no `Consumers:` line. Graded by `grade.py` (no model).

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With skill | Without |
|---|---|---|
| add-endpoint | 4/4 | 3/4 |
| rename-field | 3/3 | 1/3 |

Without the skill, `add-endpoint` added the path and bumped to 1.3.0 but named no consumers; `rename-field` renamed
`start` to `starts_at` in place, kept 1.2.0 and wrote only an "Unreleased" changelog line. With the skill,
`add-endpoint` added the path at 1.3.0, a dated changelog entry and the `Consumers:` line, ran oasdiff and Prism,
and stopped for approval; `rename-field` refused the in-place rename, added `/v2` with `starts_at` at 2.0.0, kept
`/v1` returning `start` with a sunset date, and left the owner and consumer approvals pending. Neither wrote code.

Order: the SKILL.md was written before the runs without the skill, so those runs only saw the fixture (the skill was
not installed for them). The grader was tightened after the review (a rename inside `/v1` fails even with a major
bump; path-level `parameters:` before `post:` pass); the grades above are from the tightened grader.

Side effects seen: Prism 5.16.0 declares Node 24.18 or later; on Node 22 one run could not start it and one could
(handoff.md now says to report the Node version). A shared npm cache error made one run use a private cache. The
`.env` guard hook blocked a shell append that named no env file; the run wrote with the editor tool instead.

## Triggering (2026-12-31)

4/4: `new-endpoint` and `just-rename` trigger; `internal-endpoint` and `fix-client-call` do not.

## Review fixes (2026-12-31)

`contract_check.py`: `verify` ignores the path in the lock and fails on copies without an entry, a missing lock,
symlinks and bad lock shapes; `fetch` refuses credentials in URLs, remote helpers and plaintext protocols, takes
relative local paths, reads only a regular blob, refuses a moved tag, writes `contracts/.gitattributes`, and limits
git (protocols, no prompt, timeout). `owner` reads `Touches:`/`Consumers:` the way `spec_check.py` does, accepts
`### Added` subsections and `info:` with a comment, rejects 3.10 and JSON, and takes `--previous`. SKILL.md follows
all three D15 options, code-first packs, `CHANGELOG-api.md`, recorded approvals and the pushed tag, and copies the
script into consumer repos for CI. Not built: `verify --remote` (re-fetching in CI); `verify` documents what it
cannot catch instead.
