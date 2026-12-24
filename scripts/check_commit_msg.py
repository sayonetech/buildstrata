#!/usr/bin/env python3
"""commit-msg hook: Conventional Commit title and a DCO Signed-off-by line.

Usage: check_commit_msg.py <commit-message-file>. Merge and revert messages that git
writes are allowed. CI checks the same rules on pull requests (.github/workflows/pr-checks.yml).
"""

import re
import sys

TYPES = "feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert"
TITLE = re.compile(rf"^({TYPES})(\([a-z0-9-]+\))?!?: \S.*$")


def main(path: str) -> int:
    lines = [ln for ln in open(path, encoding="utf-8").read().splitlines() if not ln.startswith("#")]
    title = lines[0] if lines else ""
    if title.startswith(("Merge ", "Revert ", "fixup! ", "squash! ")):
        return 0
    problems = []
    if not TITLE.match(title):
        problems.append(f'title "{title}" is not a Conventional Commit, e.g. "feat(architect): ask B12 as three questions"')
    if not any(ln.startswith("Signed-off-by: ") for ln in lines):
        problems.append("no Signed-off-by line: commit with `git commit -s` (see DCO)")
    for p in problems:
        print(f"commit-msg: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
