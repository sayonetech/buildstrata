# shellcheck shell=bash disable=SC2034
# The commands the hooks in this folder run. Each is a shell command line, run from the repo root.
# Empty means "not set yet": the hook prints a note and does nothing.
# The pinned tools first, as in the Makefile and the git hooks:
# shellcheck source=/dev/null
if [ -f "$(dirname "$0")/../../scripts/tools-path.sh" ]; then . "$(dirname "$0")/../../scripts/tools-path.sh"; fi
# From the fastapi stack pack. The Makefile has the same commands.
FORMAT_CMD="uv run ruff format --extend-exclude .claude,scripts/check-coverage.py"
LINT_CMD="uv run ruff check --extend-exclude .claude,scripts/check-coverage.py"
TEST_CMD="uv run pytest"
