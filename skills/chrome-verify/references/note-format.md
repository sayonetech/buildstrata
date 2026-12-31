# The verification note

`docs/superpowers/verification/YYYY-MM-DD-<feature>.md`, one per feature. `verify_check.py` reads its `## Results`
table; the rest is for people.

```markdown
# Verification: My bookings

Spec: docs/superpowers/specs/2026-12-30-booking-list-design.md
Driver: Playwright CLI (phone: iPhone 13 emulation)
App: `make dev` at 2026-12-31 10:20, with the seeded test accounts for Member and Admin

## Results

| AC | Role | Width | Result | Evidence |
|---|---|---|---|---|
| AC-1 | Member | desktop | pass | Opened My bookings with two bookings; both listed, 18:00 before 19:30 (screenshots/ac1-member-desktop.png) |
| AC-1 | Member | phone | pass | Same steps; list stacks, order kept |
| AC-4 | Member | desktop | fail | Cancel on a booking 1 h away: no warning shown, booking cancelled at once |
| AC-8 | Member | desktop | n/a (not browser-checkable) | The payments job runs on the server; checked by acceptance-criteria-tracer |

## Failures

- AC-4 (Member, desktop): steps, expected, actual; bug issue drafted, not filed.

## Not walked

- Anything blocked, and why.
```

Rules the script checks:

- Columns, in this order: `AC | Role | Width | Result | Evidence`.
- Width: `desktop` or `phone`. Every live criterion needs a row for each width the project supports, except an `n/a`
  row, which covers every width.
- Result: `pass`, `fail`, `blocked` or `n/a (...)`. A blank result fails.
- Evidence: what was done and seen (and a screenshot path, if any). A `pass` or `n/a` row with no evidence fails.
- Each role the criterion concerns gets its own rows (`Member`, `Admin`, as the spec's Roles name them).
