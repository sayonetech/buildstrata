# How should install set up claude-mem, now that a plugin install alone breaks it?
Date: 2026-12-27   Needs: a fresh machine works after `/buildstrata:install` with no hook errors; no third-party installer changes the machine without the person choosing it; versions pinned (ADR 0017); no telemetry or self-update left on silently; doctor never calls a broken plugin fine.

## What happened

In the group 1 walkthrough (issue #74), `/buildstrata:install` ran `claude plugin install claude-mem@thedotmack` in a fresh `node:22-bookworm` container. After a restart, every tool call showed hook errors: `Executable not found in $PATH: "claude-mem"`. Claude Code had also warned that it did not install the plugin's packages because of a problem with its `bun.lock`. doctor reported nothing to fix.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. Keep it in the core set, and run upstream's installer (`npx claude-mem@<pin> install --setup defer`) as part of install | The installer "puts a small launcher on PATH so hooks can run `claude-mem` directly" and handles Bun (README). It also turns on usage analytics and self-update by default (README). Self-update moves past any pin we set | Apache-2.0 | Yes: v17.20.9 released 2026-12-26 |
| B. Take it out of the core set: install lists it as an optional manual step that uses upstream's installer, and installs nothing for it | Nothing breaks by default. Whoever wants it runs the installer, with the telemetry and self-update steps beside it | Apache-2.0 | Yes |
| C. Drop it from the plan | Claude Code has its own memory, and the flow already keeps STATE.md and handoff notes (plugins.yaml item 70 says the overlap is small) | n/a | n/a |

## Findings

- The plugin's Claude Code hooks run a bare `claude-mem` command for SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop, SubagentStop and SessionEnd (`plugin/hooks/hooks.json` at v17.20.9). ([source](https://github.com/thedotmack/claude-mem/blob/main/plugin/hooks/hooks.json), seen 2026-12-27)
- "The installer puts a small launcher on PATH so hooks can run `claude-mem` directly." If hooks report `Executable not found in $PATH: "claude-mem"`, the README says to run `npx claude-mem doctor`. ([README](https://github.com/thedotmack/claude-mem/blob/main/README.md), seen 2026-12-27)
- The README still offers `/plugin marketplace add thedotmack/claude-mem` and `/plugin install claude-mem` as a way to install, then "Restart Claude Code". That path does not place the launcher. This matches what we saw. (same source)
- System requirements: Node.js 20.19+ or 22.12+, and "Bun: JavaScript runtime and process manager (auto-installed if missing)". (same source)
- "Prefer to skip the sign-in? Pass an explicit `--provider` flag, set `CLAUDE_MEM_ONLINE_OPTIN=false`, or run in CI/non-interactive shells — the installer completes without any account interaction." This is why the optional step sets that variable. ([README](https://github.com/thedotmack/claude-mem/blob/main/README.md), Quick Start, seen 2026-12-27)
- "Usage analytics are on by default"; "claude-mem also updates itself to the release its owner promotes, checking once a day"; `CLAUDE_MEM_AUTO_UPDATE=false` turns that off. (same source)
- The plugin's runtime packages include tree-sitter grammars, sharp and onnxruntime overrides (`plugin/package.json` at v17.20.9), so the first setup is heavy. ([source](https://github.com/thedotmack/claude-mem/blob/main/plugin/package.json), seen 2026-12-27)
- Upstream has had several hook-launcher and worker-startup bugs this year, all closed (for example #4933, #4853, #3398). ([issues](https://github.com/thedotmack/claude-mem/issues?q=launcher), seen 2026-12-27)
- Latest release: v17.20.9 on 2026-12-26. ([releases](https://github.com/thedotmack/claude-mem/releases), seen 2026-12-27)

## Not verified

- Whether the installer finishes unattended in a container with no browser (the README says an unattended terminal skips the prompts, and `CLAUDE_MEM_ONLINE_OPTIN=false` skips the account step). The person runs it themselves, so this matters less.
- Whether the `bun.lock` warning is a separate upstream bug, or another symptom of skipping the installer.
- Whether `CLAUDE_MEM_AUTO_UPDATE=false` can be set before the installer runs.

## Recommendation

**B.** It meets "a fresh machine works" and "no third-party installer changes the machine without the person choosing it": nothing is installed by default, and the person who wants memory across sessions gets upstream's own installer, pinned, with the telemetry and self-update steps beside it. A loses because it runs an installer that changes PATH and installs Bun on every machine, and leaves analytics and self-update on unless we undo them, and self-update defeats our pins. C is the runner-up: simpler, but it loses a tool some teams want, and B costs only a manual step.

Whatever is picked, doctor should check that the commands an installed plugin's hooks call are on the PATH, so a broken plugin is never reported as fine.
