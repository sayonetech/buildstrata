# Which browser driver chrome-verify uses by default

Date: 2026-12-31   Needs: walk a finished front-end feature as each role, at desktop and phone widths, in any
project with a web front end; work with any model provider and in CI; keep a separate login per role; no paid
service or account beyond what the project already has; open source and maintained.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| Playwright CLI / MCP | `playwright-cli` resizes the page, saves and loads a session per role (`state-save` / `state-load`), and runs headless; `playwright-mcp`'s README points coding agents to the CLI. Both have official Claude Code plugins ([playwright-mcp](https://github.com/microsoft/playwright-mcp), seen 2026-12-31) | Apache-2.0 | v0.0.88 and v0.1.27, 2026-12-17 |
| Playwright test agents | `npx playwright init-agents --loop=claude` writes planner, generator and healer agents into a project; plans in `specs/`, tests in `tests/` ([docs](https://playwright.dev/docs/test-agents), seen 2026-12-31). No idea of our criteria or roles | Apache-2.0 | 1.66.1, 2026-12-18 |
| Claude in Chrome | Drives the developer's visible Chrome and shares its logins; needs a direct Anthropic plan and `/login`; not on WSL, other providers or ZDR orgs; pauses at login pages ([docs](https://code.claude.com/docs/en/chrome), seen 2026-12-31) | proprietary | Anthropic |
| chrome-devtools-mcp | Emulates devices and resizes; strong for debugging ([repo](https://github.com/ChromeDevTools/chrome-devtools-mcp), seen 2026-12-31) | Apache-2.0 in the installed 1.11.0; the GitHub API reports BSD-3-Clause | 1.17.0, 2026-12-17 |

## Findings

- Only Playwright keeps a separate saved session per role, so one walk can switch between roles without logging in
  and out of the developer's own browser (playwright-cli README, seen 2026-12-31).
- Claude in Chrome does not run with third-party providers, on WSL or in ZDR organisations, and it needs a visible
  window, so it cannot run in CI ([docs](https://code.claude.com/docs/en/chrome), seen 2026-12-31).
- The agents that do the walking and test writing already exist in `agents/catalog.yaml` (`qa-tester`,
  `test-author`); they need a browser tool, not a specific one.
- Passed flows become Playwright tests (docs/workflow.md, step 6), so a Playwright walk uses the same locators the
  tests will.

## Not verified

- How faithful Claude in Chrome is at phone widths (it resizes a desktop window; no device emulation documented).
- chrome-devtools-mcp's licence: the installed copy and the GitHub API disagree.

## Recommendation

Playwright (CLI first, MCP where the CLI is not available) is the default driver. It runs headless and in CI, works
with any provider, keeps a session per role and emulates phones, and its locators carry over to the tests.
Runner-up: Claude in Chrome, which lost on provider and platform limits and on per-role sessions; it stays an
option a developer can choose.
