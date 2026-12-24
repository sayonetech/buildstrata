#!/usr/bin/env bash
# Fails when a SKILL.md reaches the size Claude Code keeps after compaction.
#
# After a compaction, Claude Code re-attaches each invoked skill cut to 20,000
# characters, so anything past the cut is lost for the rest of the session.
# Content a skill needs only sometimes belongs in references/.
# Measures bytes (stricter than characters). Adapted from Superpowers (MIT).
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LIMIT=20000
failed=0
for skill in "$REPO_ROOT"/skills/*/SKILL.md "$REPO_ROOT"/.claude/skills/*/SKILL.md; do
  [[ -f "$skill" ]] || continue
  size=$(wc -c <"$skill" | tr -d ' ')
  if ((size >= LIMIT)); then
    echo "FAIL: ${skill#"$REPO_ROOT"/} is $size bytes (limit: under $LIMIT)" >&2
    failed=1
  fi
done
((failed)) && { echo "Move what the skill needs only sometimes into references/." >&2; exit 1; }
echo "PASS: every SKILL.md is under $LIMIT bytes"
