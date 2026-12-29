# shellcheck shell=bash disable=SC2034
# The commands the hooks in this folder run. Each is a shell command line, run from the repo root.
# Empty means "not set yet": the hook prints a note and does nothing.
# The pinned tools first, as in the Makefile and the git hooks:
# shellcheck source=/dev/null
if [ -f "$(dirname "$0")/../../scripts/tools-path.sh" ]; then . "$(dirname "$0")/../../scripts/tools-path.sh"; fi
# From the flutter stack pack. The Makefile has the same commands.
FORMAT_CMD="dart format lib test"
LINT_CMD="flutter analyze"
TEST_CMD="flutter test"
