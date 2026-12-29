# 0046: The repo layout and the hosting are always asked

- Status: Accepted
- Date: 2026-12-29
- Issue: [#121](https://github.com/sayonetech/buildstrata/issues/121)

## Context

Accepting the proposed architecture (B10) answered B2 (repo strategy), F1 (infrastructure tool), F2 (cloud) and F3 (compute) without a question of their own. These four decide how many repositories a person gets, which cloud account they need and what they pay for, and they are awkward to undo after generation. In a trial they were settled by one yes to a list of assumptions, and adding a mobile app afterwards did not ask about the repo layout again.

The issue defines the behaviour wanted, so there is no research note: no tool, format or default is chosen here.

## Decision

- An accepted proposal gives B2, F1, F2 and F3 a value, not an answer. Each is asked right after "Accept", never in a question about something else: B2 alone, then F2, then F1 with F3 (F2 = "Not yet (local only)" skips both, ADR 0039).
- The proposal's value is shown first, with the house default beside it when it differs. When the value comes from the requirements, the question quotes the line.
- A value the person keeps is saved as `source: architect, confirmed: true`; another one as `source: user`. Until then it drives no condition, and `check --ready` lists the question as still to ask.
- B2 is asked once C1 (web app) and E1 (mobile app) are answered. It is saved with `asked_with`, the two answers it was given for. When one of them changes, B2 is asked again, with the current answer first.
- An app added after "Accept" gets its own questions (sections C and E), because the proposal held no answer for it.
- A profile already approved keeps its answers: a re-run asks nothing new. When it goes back to `draft`, B2 is asked once more, and so are F1, F2 and F3 if the architect answered them.

## Options considered

- **Ask before the proposal.** The person would choose without seeing the design, and the architect could no longer weigh the choice.
- **Keep the skip and list the four values more clearly at Accept.** One yes would still settle four expensive choices.
- **Ask them again only at the summary.** The architecture document and the ADRs would already be written for the other value.

## Consequences

- Up to three more screens when an architecture is accepted.
- `skip_if_architecture` no longer covers these four questions; the engine lists them in `OWN_QUESTION`.
- The architect asks them before it writes `docs/architecture.md` and the ADRs, so those record the final choice. The engine asks them again if they were missed.
