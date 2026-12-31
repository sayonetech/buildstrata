# docs/system/: the living docs

ADR 0051. One file per capability (an area of the product), saying how it behaves now. `archive_check.py` reads every
list item in `docs/system/*.md` as a rule and checks its citation.

```markdown
# Bookings

How bookings behave now. Each rule cites the spec and criterion it came from; history is in the specs and git.

## My bookings

- A member sees their upcoming bookings, soonest first.
  (docs/superpowers/specs/2026-12-30-booking-list-design.md AC-1)
- A booking whose class has started is not listed. (docs/superpowers/specs/2026-12-30-booking-list-design.md AC-2)
- Cancelling 2 hours or more before the class returns it to the member's pack.
  Source: docs/superpowers/specs/2026-12-30-booking-list-design.md AC-3
```

Rules:

- **Name files for areas** (`bookings.md`, `billing.md`, `accounts.md`), lower case. Reuse a file that exists.
- **One rule per list item**, present tense, what a user or the system sees. Keep prose that is not a rule out of
  list items (the checker treats every item as a rule).
- **Cite** `(<spec path> AC-n)`, `(<spec path> AC-1, AC-2)` or `Source: <spec path> AC-n`, the spec path from the
  project root (backticks allowed). The citation must be on the item's line or on an indented line under it. A rule
  that rests on two specs cites both: `(<spec A> AC-2; <spec B> AC-1)`.
- **Only passed criteria.** A criterion with a fail, blocked or missing row in the verification note stays out until
  a later walk passes it.
- **Change, don't append.** When this feature changes a rule an older spec set, rewrite the rule and cite the new
  criterion; when it removes behaviour, delete the rule.
- **Roles and copy** that a criterion fixes belong in the rule ("Admins see any member's bookings and cannot cancel").
  Copy the spec's `Copy` text exactly when a rule quotes it.
- **Nothing without a criterion.** Behaviour the spec describes outside its criteria (a `States` line, say) stays out
  until a criterion covers it and passes. Rules already in the file with no citation stay as they are.
