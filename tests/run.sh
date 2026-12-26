#!/usr/bin/env bash
# Fast, free tests: no model calls. Runs on every pull request.
# Live tests (tests/triggering, tests/<skill>/evals.json) cost money; see docs/testing.md.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# Run from a git hook (pre-commit), git exports GIT_DIR and GIT_INDEX_FILE pointing at this repo. A test that runs
# `git init`, `git config` or `git add` in a temp folder would then act on this repo instead: from a worktree it set
# core.bare=true and a test user in the shared .git/config, and staged deletions. The tests make their own repos.
# Every GIT_* variable goes (GIT_CONFIG_*, GIT_AUTHOR_*, GIT_CEILING_DIRECTORIES too), except GIT_EXEC_PATH, which git
# needs to find its own programs (#42). Test files also clear them themselves, for a file run on its own.
while IFS= read -r name; do
  [[ "$name" == GIT_EXEC_PATH ]] || unset "$name"
done < <(compgen -e | grep '^GIT_' || true)
status=0
for t in tests/skills/test-*.sh tests/hooks/test-*.sh; do
  echo "== $t"
  bash "$t" || status=1
done
echo "== python unit tests (tests/*/test_*.py)"
for d in tests/*/; do
  ls "$d"test_*.py >/dev/null 2>&1 || continue
  python3 -I -m unittest discover -s "$d" -p 'test_*.py' || status=1
done
exit $status
