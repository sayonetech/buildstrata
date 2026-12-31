# The UI spec

`docs/superpowers/specs/YYYY-MM-DD-<topic>-ui-spec.md`, next to the feature spec it serves. `ui_spec_check.py` reads
the `## Screen:` sections; the rest is for people.

```markdown
# My bookings: UI spec

Spec: docs/superpowers/specs/2026-12-30-booking-list-design.md
Approved: (who, date)

## Screen: My bookings

Source: design-system/climbing-gym/MASTER.md (no designer; sample shown 2026-12-31, not committed)
Criteria: AC-1, AC-2, AC-6

### Layout

Page header, then the list in one column, max 720 px, page padding `space-6`. Phone (< 640 px): full width,
padding `space-4`, rows stack (class name over time).

### Components

- Booking row: class name (`text-lg`), start time in gym local time (`text-sm`, `muted`), the cancel button (spec
  Copy: cancel button), secondary style, right-aligned; hidden for an admin viewing a member.
- Pager: Previous and Next, shown past 20 bookings (spec States: many).

### States

- Empty: centred text, spec States: empty, `muted`, no illustration.
- Loading: one spinner where the list goes, 200 ms delay before showing.
- Error: inline alert above the list, spec States: error, with a retry button.

### Accessibility

- The list is a `<ul>`; each cancel button's label names its class.
- Focus moves to the dialog on open and back to the row's button on close.
- Contrast 4.5:1 for text, tokens from MASTER.md.

## Screen: Cancel dialog

Source: design-system/climbing-gym/MASTER.md
Criteria: AC-3, AC-4
...
```

Rules the script checks:

- Each screen is `## Screen: <name>` with a non-empty `Source:` line (a Figma frame link, a design artifact, the
  prototype path, or MASTER.md) and a `Criteria:` line citing the spec's live criteria.
- Each screen has `### Layout`, `### Components`, `### States` and `### Accessibility`.
- No `Open:` lines are left at approval.
- Copy is cited, not restated: text in quotes in the spec's `Copy` or `States` must not appear in quotes here.
- The file name ends in `-ui-spec.md`.

What a good one also has (the reviewer checks it): tokens by name rather than raw values, both widths the project
supports, the look of every state the spec lists, and the role differences (what an admin sees that a member does not).
