#!/usr/bin/env bash
# Live test: does a prompt make Claude Code invoke the expected Buildstrata skill?
# Costs model usage. Not run on pull requests; see docs/testing.md.
#
# Usage: tests/triggering/run-test.sh <skill> <prompt-file> [should_trigger=yes|no] [max_turns=3]
# Runs `claude -p` in an empty temp project with this repo loaded by --plugin-dir,
# then looks for a Skill tool call naming buildstrata:<skill> in the stream-json log.
# Adapted from Superpowers' tests/explicit-skill-requests (MIT).
set -euo pipefail
SKILL="${1:?skill name}"; PROMPT_FILE="${2:?prompt file}"; SHOULD="${3:-yes}"; TURNS="${4:-3}"
PLUGIN_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(mktemp -d "${TMPDIR:-/tmp}/buildstrata-trigger.XXXXXX")"
mkdir -p "$OUT/project"
# A prompt may need a PRD in the project: copy the sibling fixture if the prompt names one.
if grep -q 'docs/requirements/prd.md' "$PROMPT_FILE"; then
  mkdir -p "$OUT/project/docs/requirements"
  cp "$PLUGIN_DIR/tests/architect/fixtures/rental-prd.md" "$OUT/project/docs/requirements/prd.md"
fi
cd "$OUT/project"
timeout 300 claude -p "$(cat "$PROMPT_FILE")" \
  --plugin-dir "$PLUGIN_DIR" \
  --permission-mode plan \
  --max-turns "$TURNS" \
  --output-format stream-json --verbose > "$OUT/log.jsonl" 2>&1 || true
if grep -q '"name":"Skill"' "$OUT/log.jsonl" && grep -qE "\"skill\":\"(buildstrata:)?${SKILL}\"" "$OUT/log.jsonl"; then got=yes; else got=no; fi
name="$(basename "$PROMPT_FILE" .txt)"
if [[ "$got" == "$SHOULD" ]]; then echo "PASS $name (triggered=$got)"; else echo "FAIL $name (triggered=$got, expected $SHOULD) log: $OUT/log.jsonl"; exit 1; fi
