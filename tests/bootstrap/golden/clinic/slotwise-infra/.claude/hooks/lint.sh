#!/usr/bin/env bash
# Stop: lint and typecheck before Claude finishes. The command is LINT_CMD in commands.sh.
# Exit 2 sends the output back to Claude, which then keeps working; a second stop in a row is let through.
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
if ! out=$(bash -c "$LINT_CMD" 2>&1); then
  printf '%s\n' "$out" >&2
  exit 2
fi
