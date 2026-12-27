#!/usr/bin/env bash
# PostToolUse(Write|Edit|MultiEdit): format after an edit. The command is FORMAT_CMD in commands.sh; in a repo of
# several apps (FORMAT_APPS), only the app of the edited file is formatted, and an edit outside the apps formats nothing.
# A failure is shown to Claude (exit 2); the edit itself is already made.
input=$(cat)
# shellcheck source=/dev/null
. "$(dirname "$0")/commands.sh"
if [ -z "$FORMAT_CMD" ]; then
  echo "set the format command in .claude/hooks/commands.sh"
  exit 0
fi
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
if [ -n "${FORMAT_APPS:-}" ]; then
  file=$(printf '%s' "$input" | python3 -I -c 'import json,sys; print((json.load(sys.stdin).get("tool_input") or {}).get("file_path") or "")' 2>/dev/null)
  rel=${file#"$PWD"/}
  rel=${rel#"$(pwd -P)"/}
  FORMAT_CMD=""
  for app in $FORMAT_APPS; do
    case "$rel" in "${app#*=}"/*) FORMAT_CMD="make ${app%%=*}-format" ;; esac
  done
  [ -n "$FORMAT_CMD" ] || exit 0
fi
if ! out=$(bash -c "$FORMAT_CMD" 2>&1); then
  printf 'The formatter failed (%s):\n%s\n' "$FORMAT_CMD" "$out" >&2
  exit 2
fi
