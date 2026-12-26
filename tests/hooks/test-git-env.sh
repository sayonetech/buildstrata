#!/usr/bin/env bash
# Tests run from a git hook must not act on the repo the hook runs in (#42). git exports GIT_DIR and more to a hook;
# here they point at a decoy repo, and the test files that run git must leave its config, hooks and index alone.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# This script runs git itself, so it clears the hook's variables first, as tests/run.sh does.
while IFS= read -r name; do
  [[ "$name" == GIT_EXEC_PATH ]] || unset "$name"
done < <(compgen -e | grep '^GIT_' || true)
fail=0
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

decoy="$tmp/decoy"
git init -q "$decoy"
git -C "$decoy" config core.bare false
printf '#!/bin/sh\nexit 0\n' > "$decoy/.git/hooks/pre-commit"
echo x > "$decoy/x" && git -C "$decoy" add x
# Contents only (no mtimes); cksum is POSIX, so it is on minimal images too.
state() { (cat "$decoy/.git/config"; ls "$decoy/.git/hooks"; cat "$decoy/.git/hooks/pre-commit"; git -C "$decoy" ls-files -s) | cksum; }
before=$(state)

check() { # description
  if [[ "$(state)" == "$before" ]]; then echo "  [PASS] $1"; else echo "  [FAIL] $1: the decoy repo changed"; fail=1; fi
}

# 1. Every test file that runs git (or imports install.py, which does) clears the hook's variables before its imports.
pattern='"git"|\bimport install\b|lefthook|git init'
missing=$(cd "$REPO_ROOT" && grep -rlE "$pattern" tests --include='test_*.py' | sort | while read -r f; do
  grep -q 'startswith("GIT_")' "$f" || echo "$f"
done)
if [[ -z "$missing" ]]; then echo "  [PASS] every git-running test file clears GIT_*"
else echo "  [FAIL] these run git but do not clear GIT_*: ${missing//$'\n'/ }"; fail=1; fi

# 2. The file that changed the hook's repo before the fix (it runs install.py into a worktree), with a hook's
# variables set. One file keeps the pre-commit hook quick; check 1 covers the rest.
t=install/test_project_scope.py
set +e
GIT_DIR="$decoy/.git" GIT_INDEX_FILE="$decoy/.git/index" GIT_WORK_TREE="$decoy" \
  python3 -I -m unittest discover -s "$REPO_ROOT/tests/${t%/*}" -p "${t#*/}" >"$tmp/out" 2>&1
code=$?
set -e
if [[ $code -ne 0 ]]; then echo "  [FAIL] $t failed with the hook variables set:"; tail -5 "$tmp/out"; fail=1; fi
check "$t leaves the hook's repo alone"

# 3. tests/run.sh clears every GIT_* variable but GIT_EXEC_PATH.
left=$(GIT_DIR=/x GIT_CONFIG_COUNT=1 GIT_AUTHOR_NAME=t GIT_CEILING_DIRECTORIES=/ GIT_EXEC_PATH=/keep bash -c '
  eval "$(sed -n "/^while IFS= read -r name; do/,/^done/p" "$1")"
  compgen -e | grep "^GIT_" || true' _ "$REPO_ROOT/tests/run.sh")
if [[ "$left" == "GIT_EXEC_PATH" ]]; then echo "  [PASS] run.sh clears GIT_* but GIT_EXEC_PATH"
else echo "  [FAIL] run.sh left: ${left//$'\n'/ }"; fail=1; fi

exit $fail
