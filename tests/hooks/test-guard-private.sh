#!/usr/bin/env bash
# The repo's privacy hook must block private material and allow normal edits.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOOK="$REPO_ROOT/.claude/hooks/guard-private.py"
fail=0
# Private-looking samples are assembled at run time so this file passes the privacy scan itself.
DRIVE="https://drive.""google.com/drive/folders/abc123"
KEY="sk-ant-""api03-abcdefghijklmnopqrstuvwxyz0123456789"
MAIL="someone@""gmail.com"
run() { # expected_exit description file_path content
  local payload
  payload=$(python3 -I -c 'import json,sys; print(json.dumps({"tool_name":"Write","tool_input":{"file_path":sys.argv[1],"content":sys.argv[2]}}))' "$3" "$4")
  set +e; echo "$payload" | CLAUDE_PROJECT_DIR="$REPO_ROOT" python3 -I "$HOOK" >/dev/null 2>&1; local got=$?; set -e
  if [[ "$got" == "$1" ]]; then echo "  [PASS] $2"; else echo "  [FAIL] $2 (exit $got, expected $1)"; fail=1; fi
}
run 0 "allows ordinary text"        "$REPO_ROOT/docs/x.md" "A normal sentence about skills."
run 2 "blocks a Google Drive link"  "$REPO_ROOT/docs/x.md" "see $DRIVE"
run 2 "blocks a private-looking key" "$REPO_ROOT/docs/x.md" "key: $KEY"
run 2 "blocks a personal email"     "$REPO_ROOT/docs/x.md" "mail $MAIL"
run 0 "allows anything in internal/" "$REPO_ROOT/internal/notes.md" "$DRIVE"
exit $fail
