---
name: decide
description: Use when a choice about Buildstrata itself has to be made - which tool, library, plugin, format, default, distribution channel or design to adopt - before writing code or changing a default. Researches with sources first, then records the decision as an ADR.
---

# Decide (research, then record)

Buildstrata recommends tools to other teams, so its own choices must rest on current, cited facts, not memory. Every non-trivial choice goes through these steps. A choice is non-trivial when it changes a default in `defaults/`, adds or drops a third-party item in `defaults/plugins.yaml`, fixes a file format, or would be awkward to undo.

## 1. Frame the question

Write one line: the decision, the options already known, and what would make one win (the needs). Ask the developer with AskUserQuestion if the needs are unclear. Do not research before the needs are written.

## 2. Research

- Use the `deep-research` skill when it is installed; otherwise run the searches yourself (web search, several angles, in one batch).
- For libraries, SDKs, CLIs and Claude Code features: Context7 or the official docs first. Claude Code behaviour (plugins, hooks, skills, MCP, settings): the official docs, or the `claude-code-guide` agent.
- For third-party plugins and skills: the upstream repo itself - licence, last release, maintenance, open issues, what it installs.
- Prefer primary sources. Note the date seen for each source. Record what you could not verify.

Save the note as `docs/research/YYYY-MM-DD-<topic>.md`:

```
# <question>
Date: YYYY-MM-DD   Needs: <the needs from step 1>
## Options
| Option | Facts that matter (with source) | Licence | Maintained? |
## Findings
- <fact> ([source](url), seen YYYY-MM-DD)
## Not verified
- <what is still assumed>
## Recommendation
<one option, the deciding needs, the runner-up and why it lost>
```

## 3. Decide with the developer

Show the recommendation and ask with AskUserQuestion: Accept (Recommended) / Pick the runner-up / Research more / Park it (goes to docs/roadmap.md as an open question). The developer decides; never mark a decision accepted on your own.

## 4. Record

On Accept or a pick, write `docs/adr/NNNN-<slug>.md` (next number) with Status, Context, Decision, Options considered, Consequences, and a link to the research note. Status is `Accepted` only when the developer said so in this conversation; otherwise `Proposed`. Then update whatever the decision changes (`defaults/`, `data/`, CLAUDE.md, roadmap) in the same change.

## Red flags

| Thought | Instead |
|---|---|
| "I know this library well" | Check current docs; versions and licences change |
| "Popular, so it's fine" | Popular is not a need. Which need does it meet, with what fact? |
| One source only | At least two independent sources for anything that sets a default |
| Copying the third-party code in | Never vendor. Reference and fetch from upstream; keep its licence |
