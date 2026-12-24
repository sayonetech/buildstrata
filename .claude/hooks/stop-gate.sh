#!/usr/bin/env bash
# Stop: do not end a turn with failing checks. Respects stop_hook_active to avoid loops.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
active="$(python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("stop_hook_active", False))')"
[ "$active" = "True" ] && exit 0
if ! out="$("$ROOT/scripts/check.sh" 2>&1)"; then
  printf 'Repository checks fail; fix before finishing (or say why not):\n%s\n' "$out" >&2
  exit 2
fi
exit 0
