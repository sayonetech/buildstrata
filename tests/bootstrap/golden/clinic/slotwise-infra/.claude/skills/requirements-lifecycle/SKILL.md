---
name: requirements-lifecycle
description: Use when starting or finishing work on a requirement, or when a requirement, an acceptance criterion or the scope changes, including a request for "a small extra" in the middle of a feature.
---

# Requirements lifecycle

Requirements live in `docs/REQUIREMENTS.md`: one row per requirement, with its ID, its text and a Status column (`todo`, `in-progress`, `completed`). The Status column is the requirement's status; keep it true.

`docs/requirements/source/` holds the documents the project started from. Never move or edit them: they are the record of what was agreed.

## Start

1. Find the requirement's row by its ID. If it is only in `source/`, add a row: its ID, its text copied exactly (never reworded), status `todo`.
2. Set its status to `in-progress` in the first commit of the work.
3. A requirement with no ID in the source documents gets one before work starts: the next free `REQ-<n>`, written beside its text wherever it is kept, with the source it came from. Never renumber an existing ID.
4. Put the requirement ID in the branch name, the spec, every issue (GitHub Issues) and the PR title.

## Finish

1. Set the status to `completed` and add the PR link in the PR that finishes it, only when every acceptance criterion has evidence in `docs/superpowers/verification/`.
2. Partly done stays `in-progress`; say what is left in the row.

A requirement with no acceptance criteria cannot be `completed`; write them first.

## When a requirement changes

A changed requirement, a new acceptance criterion or added scope is a change, however small, and whoever asks for it.

- Rule: Stop and ask for a revised estimate before planning the changed work.
- Log it in `docs/estimation/changes.md`: date, requirement ID, what changed, who asked, the effect on the estimate.
- Record the new text and keep the old text with the date, where the requirement lives.
- The estimate comes from the person who owns the estimate, never from you; a user's go-ahead is not a revised estimate.
- Add no requirement entry (row, file or issue) and no code for the change until the revised estimate is agreed. Do not build the extra quietly inside the current work, even when it looks like five minutes.
