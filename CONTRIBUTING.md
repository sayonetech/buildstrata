# Contributing to Buildstrata

Thanks for helping. Buildstrata is mostly Claude Code skills, data files (YAML) and templates, so most contributions are Markdown and YAML. You do not need to be an expert to help: fixing a confusing question, adding a stack pack or improving a doc all count.

## Ways to contribute

- **Report a bug or a bad recommendation**: [open an issue](https://github.com/sayonetech/buildstrata/issues/new/choose).
- **Propose a skill, plugin or stack** for the install set: use the *Skill or plugin proposal* or *Stack pack request* form.
- **Ask a question or share an idea**: [Discussions](https://github.com/sayonetech/buildstrata/discussions).
- **Send a pull request**: for anything bigger than a typo, open an issue first so we can agree on the approach.

A pull request takes one of two routes:

- **Everyday changes**: a stack pack, a fix to a skill or a question's wording, a doc, a bug. Send it as a normal pull request, with tests where it changes code. You do not write a decision record.
- **Decisions**: a new default, a third-party tool in the install set, a file format, or anything hard to undo (see [decisions](docs/contributing/decisions.md)). These need a research note and a decision record (ADR). The maintainers write them, usually with the `decide` skill. Open an issue or a discussion with your case and the facts you have, and a maintainer takes it from there.

Both routes keep the rule above: for anything bigger than a typo, open an issue first.

## Development setup

You need Git, Python 3.10+, [uv](https://docs.astral.sh/uv/) (recommended, for the checks) and Claude Code.

Install the plugins we use to build Buildstrata itself:

```text
/plugin marketplace add anthropics/claude-plugins-official
/plugin install skill-creator@claude-plugins-official
/plugin install plugin-dev@claude-plugins-official
```

Then:

```bash
git clone https://github.com/<you>/buildstrata.git
cd buildstrata
pre-commit install --hook-type pre-commit --hook-type commit-msg   # once; needs pre-commit (brew or `uv tool install pre-commit`)
scripts/check.sh                  # repository checks
tests/run.sh                      # fast tests, no model calls
claude plugin validate .          # Claude Code's own manifest and skill validation
claude --plugin-dir .             # try your changes, e.g. /buildstrata:architect in an empty folder
```

The repo ships a `.claude/` setup for contributors: hooks that block private data and run the checks, a `decide` skill for researched decisions, and reviewer agents (`skill-reviewer`, `oss-hygiene-auditor`).

The [contributor guide](docs/contributing/README.md) covers the architecture, writing and testing skills, decisions and triage.

## How we work

- **Decisions need sources.** A new default, plugin, format or dependency comes with a research note in `docs/research/` and a decision record in `docs/adr/`. The maintainers write them with the `decide` skill; the sources you bring in the issue are what it starts from.
- **Never copy third-party skills or plugins in.** Add them to `defaults/plugins.yaml` with their upstream URL and license; the `install` skill installs them. If you adapt a file, keep its license header and credit it in ACKNOWLEDGMENTS.md.
- **One home for each fact.** Question and option text: `data/questionnaire.yaml`. Defaults: `defaults/house-defaults.yaml`. Skills cite question ids instead of repeating text.
- **No favoured stack.** Recommendations must come from a project's needs, never from habit.
- **Skills.** Frontmatter `name` matches the folder; `description` starts with "Use when…" and names the triggers. Keep `SKILL.md` lean and move big tables to `references/`. Build and test skills with skill-creator: write the pressure scenarios first, watch them fail without the skill, then pass with it.
- **Nothing private.** No company, client or personal names, internal links, emails or secrets. The hooks and CI block them.

## Commits and pull requests

1. Branch from `main`.
2. Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `chore:`…). The release notes and version numbers are generated from them, so the type matters: `feat` = minor, `fix` = patch, `feat!` or `BREAKING CHANGE:` = major.
3. **Sign off every commit** (see below).
4. Run `scripts/check.sh` and `claude plugin validate .` before pushing.
5. Open the pull request and fill in the template: Summary, Evidence, Merge danger.
6. CI must be green and a maintainer must approve. We squash-merge, so the PR title must be a Conventional Commit too.

## Using AI agents

Agents are welcome; most of this repo was written with Claude Code. The person stays responsible:

- Fill in the "who is submitting" section of the template and write the summary yourself.
- Review the whole diff before opening the PR.
- The `Signed-off-by` line is yours, never the agent's. You may credit the tool with an `Assisted-by: Claude Code (model)` trailer.

## Developer Certificate of Origin (DCO)

We use the [Developer Certificate of Origin 1.1](DCO) instead of a Contributor License Agreement. By signing off a commit you certify that you wrote it, or otherwise have the right to submit it, under the project's license (Apache-2.0). Your contribution stays yours; you license it to the project under Apache-2.0, the same terms everyone receives.

Add the sign-off with `-s`:

```bash
git commit -s -m "feat(architect): ask B12 as two questions"
```

This appends a line with your name and the email of your Git identity:

```text
Signed-off-by: Your Name <you@example.com>
```

Use your real name (or the name you are known by in the community). Forgot it? Fix the last commit with `git commit --amend -s --no-edit`, or every commit on the branch with `git rebase --signoff main`, then `git push --force-with-lease`.

A CI check blocks pull requests with unsigned commits.

## Code of Conduct

Everyone taking part is expected to follow our [Code of Conduct](CODE_OF_CONDUCT.md).
