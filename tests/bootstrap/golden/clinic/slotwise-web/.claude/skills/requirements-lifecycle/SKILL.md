---
name: requirements-lifecycle
description: Use when starting or finishing work on a requirement, or when a requirement, an acceptance criterion or the scope changes, including a request for "a small extra" in the middle of a feature.
---

# Requirements lifecycle

Requirements live in `docs/requirements/`. The folder a requirement's file is in is its status; keep it true.

| Folder | Means | The file moves here when |
|---|---|---|
| `todo/` | Agreed, not started | It is agreed |
| `in-progress/` | Being built | Work on it starts (brainstorming) |
| `completed/` | Built, verified and merged | The PR that finishes it merges |

`source/` holds the documents the project started from. Never move or edit them: they are the record of what was agreed.

## Start

1. Find the requirement by its ID in `todo/`. If it is only in `source/`, create `todo/<ID>-<short-name>.md` with its ID, its text copied exactly (never reworded) and where it came from.
2. `git mv` the file to `in-progress/` in the first commit of the work.
3. Put the requirement ID in the branch name, the spec, every issue (GitHub Issues) and the PR title.

## Finish

1. Move the file to `completed/` in the PR that finishes it, only when every acceptance criterion has evidence in `docs/superpowers/verification/`.
2. Add the PR link and the date at the end of the file.
3. Partly done stays in `in-progress/`; list what is left in the file.

## When a requirement changes

A changed requirement, a new acceptance criterion or added scope is a change, however small, and whoever asks for it.

- Rule: Stop and ask for a revised estimate before planning the changed work.
- Log it in `docs/estimation/changes.md`: date, requirement ID, what changed, who asked, the effect on the estimate.
- Update the requirement file to the new text and keep the old text under a "Changes" heading with the date.
- Do not build the extra quietly inside the current work, even when it looks like five minutes.
