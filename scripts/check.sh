#!/usr/bin/env bash
# Run repository checks. Uses uv to provide PyYAML when available; falls back to system python.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if command -v uv >/dev/null 2>&1; then
  exec uv run --quiet --no-project --with pyyaml python -I "$ROOT/scripts/check.py" "$@"
fi
exec python3 -I "$ROOT/scripts/check.py" "$@"
