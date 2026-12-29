# Git hooks

[Lefthook](https://lefthook.dev) runs these on your machine; `lefthook.yml` lists them. `./setup` installs them, and `lefthook install` installs them again (after a fresh clone, or if they stop running). They use the tools that `./setup` installed, so your shell needs no change (`scripts/tools-path.sh`).

Before each commit:

- **format** formats the staged files and adds the changes to the commit.
- **lint** lints them. A finding stops the commit: fix it and commit again.
- **secret-scan** stops a commit that holds what looks like a key or password (`.claude/hooks/block-secrets.py`, the same check CI and Claude Code run).

On each commit message, **conventional-commit** checks that the first line follows [Conventional Commits](https://www.conventionalcommits.org): a type such as `feat`, `fix` or `docs`, then a colon and a summary, for example `fix(api): reject an empty title`.

CI runs the same checks, so skipping a hook (`git commit --no-verify`) only moves the failure to the pull request.
