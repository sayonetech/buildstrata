# 0044: Requirements ids are named by their source, question ids stay

- Status: Accepted
- Date: 2026-12-28
- Issue: [#95](https://github.com/sayonetech/buildstrata/issues/95) (item 7)

## Context

Issue #95, item 7. A requirements document often numbers its items (R1, A3, F2) with the same letters and digits as
the questionnaire's question ids. In a pre-fill note, a follow-up or an open question, "R1" can then mean either the
document's item or question R1 ("How are the requirements written?").

## Decision

Question ids stay as they are. Wherever both could be meant, Buildstrata names the source: `requirements R1` for the
document's item, `question R1` for the questionnaire's. `skills/bootstrap/references/asking.md` and
`skills/bootstrap/references/profile.md` say where.

The maintainer decided this on 2026-12-28.

## Options considered

- **Rename the question ids** (for example a `Q-` prefix): removes the clash everywhere, but breaks every profile
  already written, every skill and reference that cites an id, and the examples. Rejected for that cost.
- **Name the source where both could be meant** (chosen): no profile or skill breaks; the clash is settled where a
  person reads it.

## Consequences

- Existing profiles, skills and examples keep working.
- A bare id in text the person reads is a question id; a requirements item is always written with `requirements`.
