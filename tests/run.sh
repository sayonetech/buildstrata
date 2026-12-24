#!/usr/bin/env bash
# Fast, free tests: no model calls. Runs on every pull request.
# Live tests (tests/triggering, tests/<skill>/evals.json) cost money; see docs/testing.md.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
status=0
for t in tests/skills/test-*.sh tests/hooks/test-*.sh; do
  echo "== $t"
  bash "$t" || status=1
done
exit $status
