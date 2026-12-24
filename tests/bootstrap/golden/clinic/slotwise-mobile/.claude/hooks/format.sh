#!/usr/bin/env bash
# PostToolUse(Write|Edit|MultiEdit): format after an edit. The command is FORMAT_CMD in commands.sh.
cat >/dev/null  # the hook JSON on stdin is not needed
# shellcheck source=/dev/null
. "$(dirname "$0")/commands.sh"
if [ -z "$FORMAT_CMD" ]; then
  echo "set the format command in .claude/hooks/commands.sh"
  exit 0
fi
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
bash -c "$FORMAT_CMD" >&2 || true  # formatting never blocks an edit
