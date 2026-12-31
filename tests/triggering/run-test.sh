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
PROMPT_FILE="$(cd "$(dirname "$PROMPT_FILE")" && pwd)/$(basename "$PROMPT_FILE")"  # the script cd's below
PLUGIN_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(mktemp -d "${TMPDIR:-/tmp}/buildstrata-trigger.XXXXXX")"
mkdir -p "$OUT/project"
# A prompt may need a PRD in the project: copy the sibling fixture if the prompt names one.
if grep -q 'docs/requirements/prd.md' "$PROMPT_FILE"; then
  mkdir -p "$OUT/project/docs/requirements"
  cp "$PLUGIN_DIR/tests/architect/fixtures/rental-prd.md" "$OUT/project/docs/requirements/prd.md"
fi
# A prompt about the my-bookings plan gets the plan-check fixture project (the spec and a plan with gaps).
if grep -q '2026-12-31-my-bookings.md' "$PROMPT_FILE"; then
  cp -R "$PLUGIN_DIR/tests/plan-check/fixtures/gaps/." "$OUT/project/"
fi
# A prompt about the booking-list spec gets the discuss fixture project (the spec with its criteria, ADRs, PRD).
if grep -q '2026-12-30-booking-list-design.md' "$PROMPT_FILE"; then
  cp -R "$PLUGIN_DIR/tests/discuss/fixtures/gaps/." "$OUT/project/"
  # A prompt that says the spec has Open: lines gets one.
  if grep -q 'Open: lines' "$PROMPT_FILE"; then
    printf '\nOpen: what happens to bookings when a member leaves the gym?\n' \
      >> "$OUT/project/docs/superpowers/specs/2026-12-30-booking-list-design.md"
  fi
fi
cd "$OUT/project"
# macOS has no `timeout`; use GNU coreutils' gtimeout when present, else run without a limit.
TO=(); if command -v timeout >/dev/null; then TO=(timeout 300); elif command -v gtimeout >/dev/null; then TO=(gtimeout 300); fi
${TO[@]+"${TO[@]}"} claude -p "$(cat "$PROMPT_FILE")" \
  --plugin-dir "$PLUGIN_DIR" \
  --permission-mode plan \
  --max-turns "$TURNS" \
  --output-format stream-json --verbose > "$OUT/log.jsonl" 2>&1 || true
if ! grep -q '"type":"system"' "$OUT/log.jsonl"; then echo "ERROR claude did not run: $(head -c 300 "$OUT/log.jsonl")"; exit 2; fi
if grep -q '"name":"Skill"' "$OUT/log.jsonl" && grep -qE "\"skill\":\"(buildstrata:)?${SKILL}\"" "$OUT/log.jsonl"; then got=yes; else got=no; fi
name="$(basename "$PROMPT_FILE" .txt)"
if [[ "$got" == "$SHOULD" ]]; then echo "PASS $name (triggered=$got)"; else echo "FAIL $name (triggered=$got, expected $SHOULD) log: $OUT/log.jsonl"; exit 1; fi
