#!/usr/bin/env bash
# PostToolUse(Write|Edit|MultiEdit): run repo checks when a checked area changes. Exit 2 shows the errors to Claude.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
file="$(python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("tool_input",{}).get("file_path",""))')"
case "$file" in
  "$ROOT"/skills/*|"$ROOT"/data/*|"$ROOT"/defaults/*|"$ROOT"/agents/*|"$ROOT"/.claude-plugin/*) ;;
  *) exit 0 ;;
esac
if ! out="$("$ROOT/scripts/check.sh" 2>&1)"; then
  echo "$out" >&2
  exit 2
fi
exit 0
