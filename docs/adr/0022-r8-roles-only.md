# 0022. R8 asks for the team's roles, not people's names or hours

Status: Accepted

Date: 2026-12-27

## Context

R8 asked "Team on the project (names, roles, hours per week)". In the walkthrough after #77, the maintainer decided not to ask for developers' names or weekly hours: nothing reads them, and the answer is copied into every generated repo's `project-profile.yaml`. Research: [docs/research/2026-12-27-r8-team.md](../research/2026-12-27-r8-team.md).

## Decision

R8 becomes "Team on the project (roles, and how many of each)", pre-filled from the estimate where it says so, for the person to confirm. Bootstrap never asks for names or hours there.

## Options considered

- **Keep names and hours**: rejected; personal details nothing uses.
- **Drop R8**: runner-up; I7 can come from R6 or the estimate, but a later capacity check and roadmap need the roles.

## Consequences

- Profiles hold roles and counts, no names. A later step that needs owners or reviewers (the roadmap, H8) asks for them when it is built.
- Existing profiles with names stay valid: R8 is free text.
- Free text can still hold names if someone types them. The question's wording and the bootstrap rule in `skills/bootstrap/references/profile.md` are the only guard; nothing strips names.
