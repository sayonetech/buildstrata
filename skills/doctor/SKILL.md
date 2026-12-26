---
name: doctor
description: Use when something in Buildstrata does not work and the cause may be the machine (a missing tool, plugin or skill, a sign-in, an old version, an MCP server that fails to connect), when a developer asks whether their machine is ready or set up correctly ("is my setup ok", "why can't Claude see the GitHub tools", "check my buildstrata install"), or before a first bootstrap on a new machine. Not for fixing a project's own code or tests.
---

# Doctor

Say what is missing, signed out or out of date on this machine, and the command that fixes each. **Check, never fix.** The person asked a question; installing, updating or signing in would change their machine without being asked. The fixes are theirs to run, or `buildstrata:install` runs most of them.

The script installs, configures and signs in to nothing. Two of its reads can touch caches: `claude mcp list` starts each MCP server to see whether it connects (an `npx` or `uvx` server may download its package), and a cloud sign-in check may refresh that tool's cached credentials.

## Run it

Run the script by its full path, from the folder you are in (it may hold `project-profile.yaml`):

```bash
python3 -I <this skill's folder>/scripts/doctor.py --profile project-profile.yaml --json
```

- No `project-profile.yaml` in the folder: leave out `--profile`; the core set is checked.
- With `--profile`, the programs the generated repos need (from each `.buildstrata/tools.json`) get one `tool:` line each, one per version floor where repos differ; a line that needs fixing names the repos. Where the pack sets a floor on the program itself its version is compared, otherwise only that it is there. `buildstrata:install` does not install these: give the line's `fix` (where to get it) for the person to run. With `--answers-file`, or without PyYAML, they are not checked: say so, and that `make setup` in each repo checks the ones setup needs.
- With `--profile` (needs PyYAML), each generated repo found (one holding `.buildstrata/manifest.json`) gets a line for each project-only plugin that serves a part it holds, checked inside that repo (ADR 0014). One "Could not check" line, `project-only items`, names what was not checked there: their skills and MCP servers, items no repo serves, or all of them when no repo was found or the repos could not be read.
- Without PyYAML, `--profile` gives a "Could not check" line for the project's extras, and the core set is still checked. To check the project's extras too, write the profile's `answers` as JSON to a file in the scratchpad and pass `--answers-file <that file>` (a file, so no answer text passes through the shell).
- `--no-mcp` skips `claude mcp list`, which starts each MCP server for a moment to see whether it connects. Use it only when the person asks to skip the MCP check; a request for a short answer is not that.
- It can take a minute or two (it checks sign-ins with their services). Give the Bash call a 5-minute timeout.
- Exit 0: nothing needs fixing. Exit 1: something does. Exit 2: it could not start (no `claude` on PATH, or bad arguments): say which, and how to fix it.

No `python3` at all: say that Python 3.11 or later is the first fix, and stop.

## Report

From the JSON (`checks`, each with `check`, `status`, `detail` and, when there is one, `fix`), short, in this order:

1. **Needs fixing**: one line each, with its `fix` as given. When several fixes are `/buildstrata:install`, say it once: one run of the installer handles all of those.
2. **Could not check**: one line each, with why, and its `fix` when it has one (the `project-only items` line keeps its `make setup` fix). Never present one of these as fine. Group the "is current" plugin lines into one.
3. **Optional**: connectors a plugin brings that wait for a sign-in on first use, or need their own setup. One short line naming them, each with its `fix` as given; never present them as problems.
4. **OK**: a count, and the names only if the person asks.

Asked for a yes or no: "yes" only when nothing needs fixing **and** nothing is "Could not check" apart from whether plugins are current (never known without a refresh) and the `project-only items` line (installed per repo, ADR 0014): then say "no problems found", and name what was not checked: whether the plugins are current, and what the `project-only items` line lists when it is there. A `repos` line (a repo not generated yet, or one that could not be read) stands in the way: say so. Otherwise say what stands in the way.

Then stop. If the person asks you to fix things:
- **Installs and updates:** run `buildstrata:install`, after saying that it installs and updates the whole set for their project, not only the broken item.
- **Sign-ins** (`gh auth login`, `aws sso login`, `/mcp` sign-ins, `az login`): never run them, even when asked in advance ("if it fails, just log me in") or afterwards. They open a browser or ask for secrets; give the command for the person to run.

## Rules

- **Read-only while checking.** Never install, update, enable, sign in, refresh a marketplace or edit a settings file as part of the check, even when the fix is one command away.
- **What doctor cannot see is "Could not check", never OK.** Do not upgrade it from your own reasoning ("it's probably signed in").
- **Never run a sign-in check yourself** (`gh auth status`, `aws sts get-caller-identity`, `az account show`), even when asked or when the token would be masked: the script runs them and discards their output. If the person doubts a result, give them the command to run in their own terminal.
- What should be there comes from the install plan (`skills/install/install-set.json`), and the minimum versions from its `requirements` (ADR 0013). Do not add, lower or waive a check or a floor: a "Needs fixing" line stays one whatever the person asks you to call it.
