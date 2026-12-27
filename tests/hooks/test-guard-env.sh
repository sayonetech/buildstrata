#!/usr/bin/env bash
# The env guard must block every real .env file, at any depth, and allow the committed templates.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOOK="$REPO_ROOT/.claude/hooks/guard-env.py"
fail=0
E=".env"  # assembled at run time, so no command line here names a secret file
run() { # expected_exit description tool key path
  local payload
  payload=$(python3 -I -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[1],"tool_input":{sys.argv[2]:sys.argv[3]}}))' "$3" "$4" "$5")
  set +e; echo "$payload" | python3 -I "$HOOK" >/dev/null 2>&1; local got=$?; set -e
  if [[ "$got" == "$1" ]]; then echo "  [PASS] $2"; else echo "  [FAIL] $2 (exit $got, expected $1)"; fail=1; fi
}
run 2 "blocks reading the root env file"      Read  file_path "$REPO_ROOT/$E"
run 2 "blocks an unlisted env file (.prod)"    Read  file_path "$REPO_ROOT/$E.prod"
run 2 "blocks an env file in a subfolder"      Read  file_path "$REPO_ROOT/apps/api/$E.local"
run 2 "blocks grepping an env file"            Grep  path      "$REPO_ROOT/$E.production"
run 2 "blocks writing an env file"             Write file_path "$REPO_ROOT/$E"
run 0 "allows the example template"            Read  file_path "$REPO_ROOT/stack-packs/go/files/$E.example"
run 0 "allows editing the example template"    Edit  file_path "$REPO_ROOT/stack-packs/go/files/$E.example"
run 0 "allows a sample template"               Read  file_path "$REPO_ROOT/$E.sample"
run 0 "allows ordinary files"                  Read  file_path "$REPO_ROOT/README.md"
run 0 "allows a name that only starts alike"   Read  file_path "$REPO_ROOT/scripts/env_example.py"
exit $fail
