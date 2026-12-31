# How docs/system/ (the living docs) is laid out

Date: 2026-12-31   Needs: when a feature is finished, `buildstrata:archive` folds its spec into docs that say how
the product behaves now; a developer or Claude starting the next feature finds the current rules for an area in one
place; each rule can be traced back to the spec and criterion it came from; works for any stack.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| One file per capability | OpenSpec keeps one living spec per capability and merges each change's ADDED / MODIFIED / REMOVED deltas into it on archive ([OpenSpec](https://github.com/Fission-AI/OpenSpec), docs/cli.md, seen 2026-12-31) | MIT (idea only) | v2.5.0, 2026-12-29 |
| One file per feature | Each finished feature's spec is copied or summarised as its own file; nothing is merged | - | - |
| No living docs (specs only) | Superpowers keeps dated specs in `docs/superpowers/specs/` and no current-state view (Superpowers 7.0.2 skills, seen 2026-12-31) | MIT | 7.1.0, 2026-12-12 |

## Findings

- Generated projects already reserve `docs/system/` and their CLAUDE.md says to "fold each spec into docs/system/",
  but the folder holds only `.gitkeep` and no format is defined (templates/common, seen 2026-12-31).
- Acceptance criteria numbers are unique only inside one spec (ADR 0049), so a rule's source must name the spec's
  path with the number.
- OpenSpec's archive is tied to its own `openspec/` layout and delta format; only the idea (one current file per
  capability, changes merged in) carries over.

## Not verified

- How large a capability file grows in a long-lived project; split rules may be needed later.

## Recommendation

One file per capability (`docs/system/<capability>.md`), current behaviour only, each rule citing its source as
`<spec path> AC-n`. Runner-up: one file per feature, which is simpler to write but spreads an area's current rules
across many files, which is the problem living docs exist to solve.
