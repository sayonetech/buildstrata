---
name: chrome-verify
description: Use when a front-end feature in a project with a web app is built and its tests pass, before code review; or when asked to walk through, click through or verify a finished screen in the browser, including "it works on my machine, just mark it verified". Not for API-only or mobile-app features, and not for checking a plan before it is built (buildstrata:plan-check).
---

# Chrome verify

Unit and API tests pass while the screen still shows the wrong button to an admin, or breaks at phone width. This
skill checks a finished front-end feature the way a person would: each acceptance criterion of the spec (ADR 0049),
as each role in the spec, at each width the project supports, in a real browser. It writes what happened, criterion
by criterion, so nobody has to take "it works" on trust. It runs after `superpowers:verification-before-completion`'s
tests pass and before `superpowers:requesting-code-review`, only in projects with a web front end (C1 = Yes).

## Steps

1. **Read** the spec the person names (`Acceptance criteria`, `Roles`, `States`, `Copy`; `Touches:` must include UI,
   else this skill does not apply) and run `spec_check.py` on it (`buildstrata:spec-template`'s script); a spec that
   fails goes back to spec-template first. Read the README's steps to run the app, and from `project-profile.yaml`:
   C9 (widths: desktop and phone, desktop only, or the tablet option, which walks phone and desktop and notes tablet
   in Evidence), H5 (when browser checks run: if it names a later point, such as before release, say so and stop,
   unless the person asked for this walk) and H3 (the end-to-end tool). No spec with criteria (a small fix): walk
   the changed screen once at each width and say so in the reply; no note.
2. **Start the app** as the README says, with test accounts for each role. Never use real people's data.
3. **Walk the criteria.** First, before any session or screenshot is saved, run
   `git check-ignore docs/superpowers/verification/screenshots/x.png`; if it is not ignored, add a `.gitignore` there
   (`*` and `!.gitignore`). Use Playwright (ADR 0050): the Playwright CLI if installed, else the Playwright MCP tools;
   Claude in Chrome only if the developer asks for it, and then record in the note that phone width was checked by
   resizing the window. Keep one saved session per role, stored in
   `docs/superpowers/verification/screenshots/` with the screenshots (they hold cookies). Hand the walk to the
   `qa-tester` agent only when the driver is an MCP tool it has; with the CLI, walk it yourself. For each criterion,
   each role it concerns and each width: do it, compare with the criterion and the spec's States and Copy (exact
   text), and record pass, fail or blocked with the steps taken. A criterion a browser cannot show (a background
   job, an API-only rule) is `n/a (not browser-checkable)` with the reason; `acceptance-criteria-tracer` checks it
   from the tests.
4. **Write the note** at `docs/superpowers/verification/YYYY-MM-DD-<feature>.md` in the format of
   `references/note-format.md`. The note holds the steps; screenshots and sessions are never committed.
5. **Check it:** `python3 -I <this skill's folder>/scripts/verify_check.py <note> --spec <spec>` (on Windows, `py`
   for `python3`; `--widths desktop` for a desktop-only project). Add the rows it says are missing. Never change a
   result except by walking it again; it exits 0 only when every row passes.
6. **Passed flows become tests** in the H3 tool (Playwright, Cypress): hand each passed flow to the `test-author`
   agent (or write it yourself), run it green, and commit it before review. H3 = No: list the flows in the note.
7. **Failures.** Fix and walk again, or, when the fix is not part of this feature, draft a bug issue (criterion, role,
   width, steps, expected, actual) and ask the developer before filing it (AskUserQuestion; without it, a plain
   question).
8. **Hand on.** All pass: say so, link the note, and go to `superpowers:requesting-code-review`. Anything blocked
   (the app would not start, no browser tool): say what blocked it; never mark it pass.

## Common mistakes

| Mistake | Instead |
|---|---|
| "Pass" because the tests pass or the code looks right | Pass only for what you saw in the browser, with the steps |
| Marking everything pass when told to hurry | Record what was walked; unwalked rows stay blocked |
| Changing a fail to pass so the check exits 0 | Walk it again; only what you see changes a result |
| Committing screenshots or saved sessions | They stay in the ignored folder; the note is the record |
