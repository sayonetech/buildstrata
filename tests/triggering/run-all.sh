#!/usr/bin/env bash
# Runs every prompt in tests/triggering/prompts/. File names: <skill>--<yes|no>--<name>.txt
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"; status=0
for f in "$DIR"/prompts/*.txt; do
  base="$(basename "$f" .txt)"; skill="${base%%--*}"; rest="${base#*--}"; should="${rest%%--*}"
  bash "$DIR/run-test.sh" "$skill" "$f" "$should" || status=1
done
exit $status
