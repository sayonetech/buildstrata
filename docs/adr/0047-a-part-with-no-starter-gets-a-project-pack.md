# 0047: A part with no tested starter gets a pack made for the project

- Status: Accepted
- Date: 2026-12-29
- Issue: [#119](https://github.com/sayonetech/buildstrata/issues/119)
- Decided by: Claude Code, on the maintainer's delegation of 2026-12-29
- Research: [How should bootstrap create a part whose stack has no tested starter?](../research/2026-12-29-parts-without-a-starter.md)

## Context

[ADR 0009](0009-stack-pack-format-and-build-order.md) says "Every other stack starts by hand, with our layer". So a person who types a stack we have no pack for, or picks a listed option without one, approves a profile and gets a folder with no app. The preview does not say so, and some READMEs call the stack "Other".

## Decision

This replaces that line of ADR 0009. The rest of ADR 0009 stands.

1. **Name every such part before approval**, with the text the person typed, and ask one question for each: generate it with Claude (recommended), switch to the nearest tested starter, or create it by hand.
2. **"Generate" makes a project-only pack.** Claude looks up the stack's official creation tool and its current version, then writes `stack-packs/<id>/` in the workspace, beside `project-profile.yaml`, in the format of our own packs. The same loader validates it, and the preview shows its exact commands. It is never added to Buildstrata.
3. **A generic `mise` toolchain**, allowed only in a project-only pack, lists the tools and exact versions for languages our packs do not cover.
4. **Nothing runs without the existing yes** to the generator commands. An app that is already there is never overwritten.
5. **The part is checked after it is created**: install, format, build, test, lint and type check, then start and health (`stackpack.py check`). A mobile app has no health check. Infrastructure (in its own repo, or `apps/infra/` of a single repo) is validated, never applied: the loader refuses the cloud tools' own applying commands. It cannot see inside a script, and that rule and the limit of attempts there are instructions to Claude. After at most three fix attempts the code is kept, and the README and the finish message name the command that still fails and its error.
6. **The README says the part was made for this project** and is not a tested starter.
7. **Two options add to an app instead of making one.** "Server-rendered by the backend (templates + HTMX / Hotwire)" adds pages and a test to the backend. "PWA only" makes the web app installable. Neither creates a repo or folder. Claude writes the addition after the app exists, `stackpack.py check --added` checks the app again and records it, and until then the README says it is not there yet.
8. **Platform apps** (A12) other than Shopify are named in the preview and the README, and are not generated. They have no stack question of their own, and each platform has its own project type, sign-in and store rules, so they need their own decision.
9. **By hand** is recorded in the profile, and the README of every layout names the missing part with the typed text.

## Options considered

- **A project-only pack (chosen).** One code path for the preview, Makefile, CI, hooks, README and re-runs.
- **Claude writes the app straight into the repo (runner-up).** Rejected: its commands cannot be shown before approval, and everything that reads a pack would need a second path.
- **A tested starter for every stack.** Rejected: a typed answer can name any stack, and each pack needs a scheduled smoke test.
- **Keep "start by hand".** Rejected as the default; it stays as the person's choice.

## Consequences

- A pack made this way has been checked once, on one machine. Our own packs have scheduled smoke tests; these do not.
- The workspace holds the pack, so a re-run needs the workspace, as it already does for the profile.
- Two generated files change for the tested packs too: a mobile or infrastructure repo gets no `docker-build` CI job, and a single repo's note about missing infrastructure code names `apps/infra/`.
- Setup takes longer for these parts, because of the lookup and the checks.
- A stack that turns up often is a candidate for a tested starter.
