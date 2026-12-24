---
name: db-migration
description: Use when adding, removing, renaming or changing a table, column, index, constraint, collection or stored document shape, when changing data models, or when a deploy runs migrations.
---

# Database migrations

Database: PostgreSQL, data access with SQLAlchemy.

Every schema change is a migration file in this repo, made with the project's migration tool and reviewed like code. Never change a schema by hand, in a console or a GUI, and never edit a migration that has already run anywhere other than your machine: write a new one.

## Expand, then contract

During a deploy the old and the new release can run side by side, and a rollback runs the old release on the new schema. So a change that would break the old release is split over releases:

1. **Expand:** add only. A new column is nullable or has a default; new tables and indexes are fine. The old release still works.
2. **Migrate:** release code that writes both shapes and reads the new one; backfill existing rows in batches.
3. **Contract:** in a later release, once nothing reads the old shape, remove it.

A rename is add, copy, switch, drop: never a one-step rename. `NOT NULL` and unique constraints come after the backfill.

## Each migration

- One change per migration, with a down step, or a comment saying why it cannot have one.
- Run it up, down and up again on a local database before the PR.
- Data backfills run in batches and are safe to run twice.
- Indexes on large tables use the database's online or concurrent option.
- The PR's "Merge danger" says whether the migration is one-way.
- If `.claude/agents/db-reviewer.md` exists, ask that agent to review the migration.

## Deploy

- Pipeline: Run automatically before deploy, after a backup.
- Backup first: a fresh backup or snapshot of the target database exists, and restoring it has been tested, before a migration runs in production.
- Rollback: Redeploy the previous image in one step; migrations stay backward compatible (expand, then contract). A migration that stops the previous release from running breaks this rollback: split it.

## Red flags

"Just add the column directly", "it's only dev", "we'll write the migration later", "rename it in place, nobody uses it yet": each one is a schema change without a migration file or without expand-then-contract. Write the migration first. If the migration command is not in CLAUDE.md, add it to the Makefile and CLAUDE.md first; never fall back to a hand-run ALTER.
