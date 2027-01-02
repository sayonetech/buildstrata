# Decisions

Buildstrata recommends tools to other teams, so its own choices must be traceable. Any choice of tool, plugin, default, format, dependency or distribution needs:

1. **A research note** in `docs/research/YYYY-MM-DD-topic.md`: the question, findings with a source and access date for each claim, the options compared, a recommendation, and a "Not verified" list. No defaults from memory.
2. **A decision record** in `docs/adr/NNNN-title.md`: context, decision, consequences, status `Proposed` until accepted under [GOVERNANCE.md](../../GOVERNANCE.md).

The maintainers write both, with the `decide` skill in `.claude/skills/`. A contributor brings the case and the facts in an issue or a discussion; an everyday change (a stack pack, a fix to a skill or to a question's wording, a doc) needs neither.

**Hard to undo** means a one-way door: a file format, a question id, a default, a public name. One-way doors get the 3-day comment period. Two-way doors, which can be reversed cheaply, can be decided in the PR.
