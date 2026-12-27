#!/usr/bin/env python3
"""commit-msg (lefthook.yml): the first line must follow Conventional Commits 1.0.0, the convention in CLAUDE.md.

    feat(api): add GET /api/v1/health
    fix!: drop the v0 routes          (! marks a breaking change)

Merge, revert, fixup! and squash! messages from git itself pass. https://www.conventionalcommits.org/en/v1.0.0/
"""

import re
import sys

TYPES = ("build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test")
HEADER = re.compile(r"^(" + "|".join(TYPES) + r")(\([\w./-]+\))?!?: \S.*$")
GIT_MADE = re.compile(r"^(Merge |Revert \"|fixup! |squash! |amend! )")


def first_line(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                return line.rstrip("\n")
    return ""


def main() -> int:
    header = first_line(sys.argv[1])
    if GIT_MADE.match(header) or HEADER.match(header):
        return 0
    print(f'Commit message: "{header}"', file=sys.stderr)
    print("The first line must be `type(scope): summary`, such as `fix(api): reject an empty title`.", file=sys.stderr)
    print(f"Types: {', '.join(TYPES)}. Add ! before the colon for a breaking change.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
