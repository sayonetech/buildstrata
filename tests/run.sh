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
echo "== python unit tests (tests/*/test_*.py)"
for d in tests/*/; do
  ls "$d"test_*.py >/dev/null 2>&1 || continue
  python3 -I -m unittest discover -s "$d" -p 'test_*.py' || status=1
done
exit $status
