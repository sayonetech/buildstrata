---
name: impact-check
description: Use when about to plan or edit existing code, including renames, signature, schema or API changes and "one-line" fixes, and before writing the plan or the first edit.
---

# Impact check

Before planning a change, and before the first edit of any change, list what it touches. The list exists before the first edit; a list written after the diff is a description, not a check. The size of the diff does not matter: a one-line change to a shared function can break every caller.

## Find

1. For each function, class, route, table, column, event, config key or env var you change, grep the whole repo for its name: `grep -rn "<name>" .` (skip dependency and build folders). Include the old symbol name as plain text (patch targets, docs, comments, runbooks).
2. Grep the test folders for the same names: those tests must still pass, and a changed behaviour needs a changed test.
3. After the change, run the same greps again and compare with the list.

Grep also finds names in strings and docs; read each hit and keep only real uses.

## Write it down

Put the list in the plan (or the PR description for a lite change) under "Impact":

- Callers and dependents, by file.
- Tests that cover the change, and tests to add.
- Docs to update: `docs/system/`, API reference, runbooks, `CHANGELOG.md`.
- Other repos or clients that call a changed API or read a changed schema.

No list, no plan. An empty list says how you searched.
