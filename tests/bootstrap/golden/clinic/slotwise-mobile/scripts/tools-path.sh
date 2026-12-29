# shellcheck shell=sh
# Puts the tools ./setup installed first on the PATH, so the git hooks (`rc` in lefthook.yml) and the Claude Code hooks
# (.claude/hooks/commands.sh) run the versions mise.toml pins, whatever else is installed. Read with `.`, never run.
# The Makefile does the same for make.
if [ -n "${LOCALAPPDATA:-}" ] && command -v cygpath >/dev/null 2>&1; then # Windows: git's own sh
  PATH="$(cygpath -u "${MISE_DATA_DIR:-$LOCALAPPDATA/mise}")/shims:$PATH"
else
  PATH="${MISE_DATA_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/mise}/shims:$PATH:$HOME/.local/bin"
fi
export PATH
