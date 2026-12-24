# Writing a skill

A skill is instructions another model follows under pressure, in sessions you will never see. Treat its text like code: every sentence changes behaviour, and a change needs evidence that it helps.

## Shape

```text
skills/<name>/
├── SKILL.md          # what to do, step by step; under 20,000 bytes
└── references/       # tables and detail read only at the step that needs them
```

- **Frontmatter.** `name` is the folder name. `description` starts with "Use when", names the situations that should trigger it, and says when *not* to use it. It is how Claude decides to load the skill, so it is a trigger, not a summary. Max 1024 characters.
- **Lean `SKILL.md`.** After a compaction Claude Code keeps only the first 20,000 characters of a loaded skill. Keep the steps in `SKILL.md`; move lookup tables, formats and long rule lists to `references/` and say at which step to read each one.
- **No development files in the skill folder.** Evals, fixtures, pressure scenarios and notes go in `tests/<skill>/`. Anything inside `skills/` is installed and read by agents at work; a test scenario found there can be taken as a real instruction.
- **Questions.** Use AskUserQuestion: at most 4 options per question ("Other" is added automatically), the recommended option first and marked "(Recommended)". Copy option text from `data/questionnaire.yaml` by id; never paraphrase it.
- **Defaults.** Read them from `defaults/house-defaults.yaml`. Never put a default in a skill, and never add one for a question listed under `no_default`.

## Style

- Say why. "Ask one question at a time, because people answer the first and skip the rest" works better than "ALWAYS ask one question".
- Use the imperative and concrete words. Name files, ids and exact option text.
- Write down the mistakes you saw in testing, with the fix, in a short "Common mistakes" table. These lines are tuned by evals: do not reword them without running the evals again.
- Credit borrowed ideas in [ACKNOWLEDGMENTS.md](../../ACKNOWLEDGMENTS.md).

## Build it test-first

1. **Write the evals before the skill.** Two or three realistic prompts in `tests/<skill>/evals.json`, with fixtures, and the checks a good result must pass (see [Testing](testing.md)).
2. **Watch it fail.** Run them without the skill (or with the current version). Read the transcripts and note what goes wrong.
3. **Write the smallest skill that fixes that,** run the evals with it, and compare. skill-creator (`/plugin install skill-creator@claude-plugins-official`) runs both arms, grades them and opens a review page.
4. **Pressure-test.** Add a prompt that tempts the model to skip a step ("just pick a stack, we're in a hurry") and check the skill holds.
5. **Tune the description** with skill-creator's description optimiser: 20 prompts, half that should trigger and half near-misses that should not.
6. Run the `skill-reviewer` agent on the skill, then open the PR with the before/after numbers.
