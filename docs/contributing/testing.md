# Testing

Two kinds of test, kept apart because one is free and the other costs model usage.

| Tier | What | Command | Runs |
|---|---|---|---|
| Static | Manifests, skill frontmatter and size, question ids, defaults, links, privacy, hook behaviour, Claude Code's plugin validation | `scripts/check.sh`, `tests/run.sh`, `claude plugin validate .` | Every commit (pre-commit) and every PR (CI). No secrets, so fork PRs run it too |
| Live | Does the model trigger the skill, and does it do the job well | `tests/triggering/run-all.sh`, skill evals in `tests/<skill>/` | By hand before a skill PR; nightly and before releases once set up |

## Static tests

`tests/run.sh` runs every `tests/skills/test-*.sh` and `tests/hooks/test-*.sh`. Add a test there when you find a rule that a script can check. Each test prints `PASS`/`FAIL` lines and exits non-zero on failure.

## Trigger tests

`tests/triggering/prompts/<skill>--<yes|no>--<name>.txt` holds one prompt per file. `run-test.sh` runs it with `claude -p` in an empty temp project with this repo loaded by `--plugin-dir`, and passes when the skill was (or, for `no`, was not) invoked. Good `no` prompts are near-misses: they share words with the skill but need something else.

## Skill evals

`tests/<skill>/evals.json` lists realistic prompts with fixtures; `tests/<skill>/grade.py` checks the outputs (for the architect: exact option text, allowed ids, 4+ stacks in 4+ languages, Proposed ADRs, assumed load). Run them with skill-creator, which also runs the previous version as a baseline and builds a review page. Put run output in `internal/evals/` (gitignored), never in the repo.

## Next: `claude plugin eval`

Claude Code ships `claude plugin eval` (generally available since 2026-09-11) for exactly this. We plan to move the trigger tests and skill evals onto it, run the cases with fixed checks nightly with an API key held in a protected environment, and run the full suite with a no-plugin baseline before each release, under a cost cap. See [the research note](../research/2026-12-24-contributor-docs-wiki-and-plugin-testing.md).
