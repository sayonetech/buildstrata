#!/usr/bin/env bash
# Stop: lint and typecheck before Claude finishes. The command is LINT_CMD in commands.sh.
# Exit 2 sends the output back to Claude, which then keeps working; a second stop in a row is let through.
# Without python3 the flag cannot be read, so every stop is let through: never a loop.
command -v python3 >/dev/null 2>&1 || exit 0
if python3 -I -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("stop_hook_active") is True else 1)' 2>/dev/null; then
  exit 0
fi
# shellcheck source=/dev/null
. "$(dirname "$0")/commands.sh"
if [ -z "$LINT_CMD" ]; then
  echo "set the lint command in .claude/hooks/commands.sh"
  exit 0
fi
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
if [ -n "${LINT_APPS:-}" ] && git rev-parse --git-dir >/dev/null 2>&1; then
  # A repo of several apps: lint only the apps this branch changed (uncommitted, new, or committed since it left
  # the default branch), so one app's broken toolchain never blocks work on another. No app changed: no lint.
  base=$(git merge-base HEAD origin/HEAD 2>/dev/null || git rev-parse --verify -q HEAD || true)
  changed=$( { [ -n "$base" ] && git diff --name-only "$base"; git ls-files --others --exclude-standard; } 2>/dev/null)
  LINT_CMD=""
  for app in $LINT_APPS; do
    if printf '%s\n' "$changed" | grep -q "^${app#*=}/"; then
      LINT_CMD="${LINT_CMD:+$LINT_CMD && }make ${app%%=*}-lint"
    fi
  done
  [ -n "$LINT_CMD" ] || exit 0
fi
if ! out=$(bash -c "$LINT_CMD" 2>&1); then
  printf '%s\n' "$out" >&2
  exit 2
fi
