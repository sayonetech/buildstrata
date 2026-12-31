# 0050: chrome-verify drives the browser with Playwright by default

- Status: Accepted
- Date: 2026-12-31
- Issue: [#173](https://github.com/sayonetech/buildstrata/issues/173)
- Research: [2026-12-31-browser-driver](../research/2026-12-31-browser-driver.md)

## Context

`buildstrata:chrome-verify` walks a finished front-end feature in a real browser, as each role in the spec, at
desktop and phone widths, and records a result for every acceptance criterion (workflow step 6). The `qa-tester` and
`test-author` agents do the walking and the test writing; they need a browser tool. The candidates are Playwright
(CLI or MCP), Claude in Chrome and chrome-devtools-mcp.

## Decision

1. **Playwright is the default driver:** the Playwright CLI where it is installed, the Playwright MCP server
   otherwise. A walk uses one saved session per role and Playwright's phone emulation for the phone width.
2. **Claude in Chrome stays optional.** A developer who prefers it can say so; the skill then notes in the
   verification file that phone widths were checked by resizing, not emulation.
3. **Screenshots stay out of git.** They go to a git-ignored folder (`docs/superpowers/verification/screenshots/`);
   the committed verification note holds the steps and the result for each criterion, role and width. Screens can
   show personal or test-account data.

The maintainer chose all three on 2026-12-31.

## Options considered

- **Playwright (chosen):** headless and in CI, any model provider, a session per role, real phone emulation, and its
  locators carry over to the Playwright tests that passed flows become.
- **Claude in Chrome:** the developer sees the walk in their own browser, but it needs a direct Anthropic plan, does
  not run on WSL, with other providers or in CI, and shares one login state.
- **chrome-devtools-mcp:** good for debugging, no per-role sessions; its licence is reported two ways.
- **Ask per project:** more setup and testing for little gain.

## Consequences

- `defaults/plugins.yaml` installs the Playwright plugin for projects with a web front end (C1 = Yes).
- The verification note's format records the driver and width method for each walk.
- Screenshots are evidence for the developer, not for the PR; reviewers read the note.
