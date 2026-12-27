---
name: doctor
description: Use when something in Buildstrata does not work and the cause may be the machine (a missing tool, plugin or skill, a sign-in, an old version, an MCP server that fails to connect), when a developer asks whether their machine is ready or set up correctly ("is my setup ok", "why can't Claude see the GitHub tools", "check my buildstrata install"), or before a first bootstrap on a new machine. Not for fixing a project's own code or tests.
---

# Doctor

Say what is missing, signed out or out of date on this machine, and the command that fixes each. **Check, never fix.** The person asked a question; installing, updating or signing in would change their machine without being asked. The fixes are theirs to run, or `buildstrata:install` runs most of them.

The script installs, configures and signs in to nothing. Two of its reads can touch caches: `claude mcp list` starts each MCP server to see whether it connects (an `npx` or `uvx` server may download its package), and a cloud sign-in check may refresh that tool's cached credentials.

## Run it

Run the script by its full path, from the folder you are in:

```bash
python3 -I <this skill's folder>/scripts/doctor.py --exit-zero
```

- It uses `project-profile.yaml` from that folder by itself when there is one; without one, the core set is checked. Do not look for the file first: reading a file that is not there shows as a failed call.
- `--exit-zero` keeps a run that finds problems from showing as a failed call; the report says what needs fixing.
- With a profile, the programs the project needs (Docker, uv, Node.js, pnpm...) are checked in the Repo tools row (`tool:` lines in `--json`): from each generated repo's `.buildstrata/tools.json`, or before any repo exists from the profile's answers, the same way generate works them out. One line per version floor where repos differ, naming the repos. A missing or too old one is a 🟠 warning (`Warning` in `--json`), not ❌: Buildstrata works without it, the project will not run. Docker also gets a line saying whether its engine is running. Where the pack sets a floor on the program itself its version is compared, otherwise only that it is there. Doctor never installs them: give the fix from the next step for the person to run, or point to `buildstrata:install`, which installs them after one yes (ADR 0024). With `--answers-file`, or without PyYAML, they are not checked: say so, and that `./setup` (or `make setup`) in each repo checks them on macOS, Linux and WSL; on Windows nothing checks them (each repo's README, Run it locally, lists them).
- With a profile (needs PyYAML), each generated repo found (one holding `.buildstrata/manifest.json`) gets a line for each project-only plugin that serves a part it holds, checked inside that repo (ADR 0014). One ⚪ Not checked line, `project-only items`, names what was not checked there: their skills and MCP servers, items no repo serves, or all of them when no repo was found or the repos could not be read.
- Without PyYAML, a profile gives a ⚪ Not checked line for the project's extras, and the core set is still checked. To check the project's extras too, write the profile's `answers` as JSON to a file in the scratchpad and pass `--answers-file <that file>` (a file, so no answer text passes through the shell). `--json` prints the checks as JSON instead of the report, for a question the report does not answer; its statuses keep their names (`OK`, `Needs fixing`, `Optional`, `Could not check`, which the report shows as ✅, ❌, 🟡 and ⚪ Not checked).
- `--no-mcp` skips `claude mcp list`, which starts each MCP server for a moment to see whether it connects. Use it only when the person asks to skip the MCP check; a request for a short answer is not that.
- It can take a minute or two (it checks sign-ins with their services). Give the Bash call a 5-minute timeout.
- Exit 2: it could not start or finish (no `claude` on PATH, an unreadable plan or `project-profile.yaml`, bad arguments): say what its error says, and how to fix it.

No `python3` at all: say that Python 3.11 or later is the first fix, and stop.

## Report

The script prints the report itself: first the next step (the one fix for every ❌, said once, or a numbered list when the fixes differ), then a Ready meter (what is in place out of what should be; 🟡 and ⚪ never count against it), then one scoreboard row per area (✅ or ❌ with "x of y"), a 🟡 Optional row and a ⚪ Not checked row, and below them the details: the missing names grouped, each optional step with its How:, and what could not be checked. Rows and sections with nothing in them are left out. Show it to the person as it is, in a code block, and add at most one or two sentences: for example that one run of `/buildstrata:install` handles everything the next step counts for it. Do not rewrite it, regroup it or repeat it in your own words: it is already the answer, and rewriting it is what made doctor slow.

- Never present a ⚪ line as fine, or a 🟡 line as a problem.
- A plugin synced from the person's Claude account counts as installed (ADR 0020): its Plugins row counts it as synced, and `--json` says which.
- When you repeat a command from the report, give it exactly as printed. Sign-ins are the person's to run (see below).

Asked for a yes or no: "yes" only when nothing needs fixing **and** nothing is ⚪ Not checked apart from whether plugins are current (never known without a refresh) and the `project-only items` line (installed per repo, ADR 0014): then say "no problems found", and name what was not checked: whether the plugins are current, and what the `project-only items` line lists when it is there. A `repos` line (a repo not generated yet, or one that could not be read) stands in the way: say so. Otherwise say what stands in the way. A full meter and "Nothing to fix." mean only that there is no ❌; they are not by themselves a yes.

Then stop. If the person asks you to fix things:
- **Installs and updates:** run `buildstrata:install`, after saying that it installs and updates the whole set for their project, not only the broken item.
- **Sign-ins** (`gh auth login`, `aws sso login`, `/mcp` sign-ins, `az login`): never run them, even when asked in advance ("if it fails, just log me in") or afterwards. They open a browser or ask for secrets; give the command for the person to run.

## Rules

- **Read-only while checking.** Never install, update, enable, sign in, refresh a marketplace or edit a settings file as part of the check, even when the fix is one command away.
- **What doctor cannot see is ⚪ Not checked, never fine.** Do not upgrade it from your own reasoning ("it's probably signed in").
- **Never run a sign-in check yourself** (`gh auth status`, `aws sts get-caller-identity`, `az account show`), even when asked or when the token would be masked: the script runs them and discards their output. If the person doubts a result, give them the command to run in their own terminal.
- What should be there comes from the install plan (`skills/install/install-set.json`), and the minimum versions from its `requirements` (ADR 0013). Do not add, lower or waive a check or a floor: a ❌ line stays one whatever the person asks you to call it.
