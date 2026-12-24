---
name: impact-check
description: Use when about to plan or edit existing code, including renames, signature, schema or API changes and "one-line" fixes, and before writing the plan or the first edit.
---

# Impact check

Before planning a change, and before the first edit of any change, list what it touches. The list exists before the first edit; a list written after the diff is a description, not a check. The size of the diff does not matter: a one-line change to a shared function can break every caller.

## Find

This project uses the code-review-graph MCP server. Use its graph tools for code relationships, not text search:

1. `semantic_search_nodes_tool` to find the functions, classes and files the change starts from.
2. `get_impact_radius_tool` on them: the callers and dependents, and the files they are in.
3. `query_graph_tool` with `tests_for` on each changed symbol: the tests that cover it.
4. After the change, `detect_changes_tool` on the diff: anything it touches that is not on the list is either added to it or undone.

The graph misses plain text: also grep for route paths, event names, column names, config keys and env vars you change, and for the old symbol name as plain text (patch targets, docs, comments, runbooks). If the graph is empty or stale, run `build_or_update_graph_tool`; if that fails, use grep for everything and say so.

## Write it down

Put the list in the plan (or the PR description for a lite change) under "Impact":

- Callers and dependents, by file.
- Tests that cover the change, and tests to add.
- Docs to update: `docs/system/`, API reference, runbooks, `CHANGELOG.md`.
- Other repos or clients that call a changed API or read a changed schema.

No list, no plan. An empty list says how you searched.
