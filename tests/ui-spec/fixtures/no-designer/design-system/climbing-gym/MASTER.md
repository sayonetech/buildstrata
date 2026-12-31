# Climbing gym: design system (MASTER)

Written once by ui-ux-pro-max on 2026-11-02; every screen follows it.

## Tokens

- Space: `space-2` 8 px, `space-4` 16 px, `space-6` 24 px.
- Colour: `ink` #1d2b36, `muted` #5b6b78, `accent` #0b6e4f, `danger` #a4262c, `line` #dde3e8.
- Type: system sans; `text-sm` 14, `text-base` 16, `text-lg` 18, `text-2xl` 24.
- Radius: `radius-md` 6 px, `radius-lg` 10 px.

## Patterns

- Lists: one column, max 720 px, rows split by a `line` rule; stack at phone width (< 640 px).
- Buttons: primary filled `accent`; secondary outlined `ink`; destructive confirm filled `danger`.
- Dialogs: max 420 px, `radius-lg`, focus trapped, Escape closes.
- Empty, loading, error: centred muted text; spinner after 200 ms; inline alert with a retry button.
- Contrast 4.5:1 minimum.
