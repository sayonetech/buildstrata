#!/usr/bin/env bash
# Tests run from a git hook must not act on the repo the hook runs in (#42). git exports GIT_DIR and more to a hook;
# here they point at a decoy repo, and the test files that run git must leave its config, hooks and index alone.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
fail=0
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

decoy="$tmp/decoy"
git init -q "$decoy"
git -C "$decoy" config core.bare false
printf '#!/bin/sh\nexit 0\n' > "$decoy/.git/hooks/pre-commit"
echo x > "$decoy/x" && git -C "$decoy" add x
state() { (cat "$decoy/.git/config"; ls -l "$decoy/.git/hooks"; cat "$decoy/.git/hooks/pre-commit"; git -C "$decoy" ls-files -s) | shasum; }
before=$(state)

check() { # description
  if [[ "$(state)" == "$before" ]]; then echo "  [PASS] $1"; else echo "  [FAIL] $1: the decoy repo changed"; fail=1; fi
}

# 1. Test files run on their own, with a hook's variables set: each clears them itself.
for t in install/test_project_scope.py install/test_install.py bootstrap/test_generate.py; do
  dir="$REPO_ROOT/tests/${t%/*}"
  set +e
  GIT_DIR="$decoy/.git" GIT_INDEX_FILE="$decoy/.git/index" GIT_WORK_TREE="$decoy" \
    python3 -I -m unittest discover -s "$dir" -p "${t#*/}" >"$tmp/out" 2>&1
  code=$?
  set -e
  if [[ $code -ne 0 ]]; then echo "  [FAIL] $t failed with the hook variables set:"; tail -5 "$tmp/out"; fail=1; fi
  check "$t leaves the hook's repo alone"
done

# 2. tests/run.sh clears every GIT_* variable but GIT_EXEC_PATH.
left=$(GIT_DIR=/x GIT_CONFIG_COUNT=1 GIT_AUTHOR_NAME=t GIT_CEILING_DIRECTORIES=/ GIT_EXEC_PATH=/keep bash -c '
  source <(sed -n "/^while IFS= read -r name; do/,/^done/p" "$1")
  compgen -e | grep "^GIT_" || true' _ "$REPO_ROOT/tests/run.sh")
if [[ "$left" == "GIT_EXEC_PATH" ]]; then echo "  [PASS] run.sh clears GIT_* but GIT_EXEC_PATH"
else echo "  [FAIL] run.sh left: ${left//$'\n'/ }"; fail=1; fi

exit $fail
