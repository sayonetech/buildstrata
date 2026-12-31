# Spec sections (ADR 0049)

Read at step 3. These sections are added to the design doc that `superpowers:brainstorming` wrote; its own sections
stay as they are. Headings may be at any level; the names must match (case does not matter).

## The `Touches:` line

One line, anywhere above the sections: `Touches:` then one or more of `UI`, `API`, `data`, `AI`, separated by
commas, or `none` alone (infra, CI or docs). It decides which sections are needed.

```markdown
Touches: UI, API
```

## Sections

| Section | When | What goes in it |
|---|---|---|
| `Requirement` | always | The id as its source gives it (`requirements R4`, a tracker key such as `PROJ-123`, or `REQ-<n>` from `requirements-lifecycle`) and its text copied exactly, never reworded. A bug fix with no requirement names its issue (`#123` or the issue link). |
| `Acceptance criteria` | always | Numbered `AC-1`, `AC-2`, ... as list items, one per behaviour a person or a test can check. |
| `Roles` | always | Who uses it and what each may do, or "One role." |
| `Compliance` | always | Personal data, audit, retention or regulation this touches, citing question ids (`G1`, `G2`, `G5`, `G8`, `F9`); or "None." |
| `States` | `UI` | Empty, loading, error and many items: what the screen shows in each. |
| `Copy` | `UI` | The exact text of buttons, messages and errors. |
| `Eval plan` | `AI` | The inputs, the bar to pass, and how it is scored. |

## Criterion forms

Each live criterion takes one form.

**Given/When/Then**, for something a person does and sees. Given, when and then appear in that order:

```markdown
- AC-1: Given a member with two upcoming bookings, when they open My bookings, then they see both, soonest first.
```

**One EARS sentence**, for a rule that always holds, an error, or API behaviour. It starts with The, When, While, If
or Where, and says "shall":

```markdown
- AC-2: The system shall not list bookings that have ended.
- AC-3: When a partner requests a date range, the system shall return the bookings in it, newest first.
- AC-4: If a booking has started, then the system shall refuse to cancel it and say that it has started.
- AC-5: While an export is running, the system shall accept new bookings.
- AC-6: Where a class has a waiting list, the system shall offer a cancelled place to the first person on it.
```

An `If` sentence needs `then` before `shall`.

## Numbering

Number from 1 with no gaps. Once the spec is approved a criterion keeps its number: a new one takes the next number,
and a dropped one stays, with the reason:

```markdown
- AC-7 (dropped: admins cancel through support): Given an admin, when they cancel a booking, then it is cancelled.
```

## Open points

Write each gray area as an `Open:` line where it belongs, then ask it. The answer replaces the line in place:

```markdown
Open: how many bookings fit on one page?
```

becomes, in `States`,

```markdown
- Many: 20 bookings a page, with Next and Previous.
```

When the person says "your call", write your choice and mark it `(Claude's call)` so a reader can tell it from their
decision. A spec with any `Open:` line (or a `TBD`) left is not ready for approval. `spec_check.py` finds `Open:`
anywhere in a line and `open:` at the start of one, outside code; put the word in backticks when it is real copy (a
ticket's "Open" status).

Out-of-scope answers go to a `Later` section at the end, written as plain points without `Open:` (the check still
reads that section for open points).

## What `spec_check.py` checks, and what it does not

- Every list item in `Acceptance criteria` is a criterion and starts with its `AC-<n>` (backticks or a checkbox
  before it are fine). Notes go in a paragraph after a blank line, or in a list under a sub-heading (`### Notes`);
  a line right under a criterion is read as part of it.
- It finds the requirement's id, not whether its text was copied exactly: compare it with the source yourself.
- It checks the form of each criterion, not whether it is testable or right; `spec-shape-reviewer` judges that.
