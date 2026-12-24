#!/usr/bin/env bash
# Fails when an installed skill folder ships material for developing the skill.
#
# Everything under skills/<name>/ is installed with the plugin, and agents read
# those folders during normal work. A pressure scenario or eval prompt found
# there can be taken as live instructions. Evals, fixtures and creation logs
# belong under tests/<skill>/. Adapted from Superpowers (MIT).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
found=$(find "$REPO_ROOT/skills" -type f \( -name 'CREATION-LOG.md' -o -name 'test-*' -o -name 'evals.json' -o -name '*-workspace' -o -path '*/evals/*' -o -path '*/fixtures/*' \) | sort)
if [[ -n "$found" ]]; then
  while IFS= read -r f; do echo "FAIL: ${f#"$REPO_ROOT"/} is skill-development material inside an installed skill" >&2; done <<<"$found"
  echo "Move it under tests/<skill>/." >&2
  exit 1
fi
echo "PASS: no skill ships evals, fixtures, scenarios or creation logs"
