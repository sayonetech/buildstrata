# 3. Decisions about Buildstrata are researched and recorded

Status: Proposed

## Context
Buildstrata recommends tools and defaults to other teams. Choices made from memory go stale quickly (plugin names, licences, generator commands, Claude Code features).

## Decision
Every non-trivial choice uses the `decide` project skill: needs first, research with dated primary sources in `docs/research/`, a decision by a person, then an ADR in `docs/adr/`.

## Consequences
Slower first decisions; defaults can be traced to sources and re-checked when upstream changes.
