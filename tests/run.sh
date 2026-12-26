#!/usr/bin/env bash
# Fast, free tests: no model calls. Runs on every pull request.
# Live tests (tests/triggering, tests/<skill>/evals.json) cost money; see docs/testing.md.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
# Run from a git hook (pre-commit), git exports GIT_DIR and GIT_INDEX_FILE pointing at this repo. A test that runs
# `git init`, `git config` or `git add` in a temp folder would then act on this repo instead: from a worktree it set
# core.bare=true and a test user in the shared .git/config, and staged deletions. The tests make their own repos.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_PREFIX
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
