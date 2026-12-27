# shellcheck shell=bash disable=SC2034
# The commands the hooks in this folder run. Each is a shell command line, run from the repo root.
# Empty means "not set yet": the hook prints a note and does nothing.
# From the nextjs stack pack. The Makefile has the same commands.
FORMAT_CMD="pnpm exec prettier --write --no-error-on-unmatched-pattern app components lib hooks store tests e2e next.config.ts playwright.config.ts vitest.config.mts eslint.config.mjs"
LINT_CMD="pnpm run lint"
TEST_CMD="pnpm exec vitest run"
