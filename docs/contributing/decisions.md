# Decisions

Buildstrata recommends tools to other teams, so its own choices must be traceable. Any choice of tool, plugin, default, format, dependency or distribution needs:

1. **A research note** in `docs/research/YYYY-MM-DD-topic.md`: the question, findings with a source and access date for each claim, the options compared, a recommendation, and a "Not verified" list. No defaults from memory.
2. **A decision record** in `docs/adr/NNNN-title.md`: context, decision, consequences, status `Proposed` until accepted under [GOVERNANCE.md](../../GOVERNANCE.md).

The `decide` skill in `.claude/skills/` walks Claude through both. One-way doors (formats, question ids, defaults, public names) get the 3-day comment period; two-way doors can be decided in the PR.
