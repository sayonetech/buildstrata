---
name: install
description: Use when a developer sets up a machine for Buildstrata, wants Buildstrata's tools installed, updated or repaired ("update my buildstrata plugins", "set up everything buildstrata needs"), runs a project's setup command, or a project profile has just been approved and its extra tools are missing. Not for adding one library to a project's code or debugging a single MCP server.
---

# Install

Install everything Buildstrata works with into the developer's own Claude Code setup, for this user and every project on the machine. **Ask nothing.** The person asked for an install; questions would turn a one-command setup into a form. Decide from the files, act, and report once at the end.

## Files

| File | Use |
|---|---|
| `install-set.json` (this folder) | The plan: every item, when it applies (`when`), and how it installs. Generated from `defaults/plugins.yaml`; never edit it here |
| `scripts/install.py` | Does the installing. Standard-library Python; uses only Claude Code's own CLI, `git` and each tool's official install command |

## Steps

1. **Run the script** by its full path, from the folder you are in (it may hold `project-profile.yaml`). It takes several minutes and prints a line per step on stderr, so give the Bash call a 10-minute timeout or run it in the background:

   ```bash
   python3 <this skill's folder>/scripts/install.py --profile project-profile.yaml --json
   ```

   - The core set (`"when": "always"`) always installs. With `--profile`, the script also installs every item whose `when` the profile's `answers` meet, a draft profile included: the tools are harmless and save time later. No profile in the folder: leave `--profile` out and only the core set installs. Never guess an answer the profile does not hold.
   - If it says `--profile` needs PyYAML, read the profile's `answers` yourself and pass them as JSON: `--answers '{"F8": {"value": "Sentry"}}'`.
   - `--include <ids>` adds items by id. Use it only when the person names an item, for example one whose `when` is `never` (optional).
   - `--dry-run` shows what would be installed and changes nothing.

   What is already installed is updated, not reinstalled: plugins through `claude plugin update`, skill checkouts with `git pull`. MCP servers and CLIs that exist are left alone. It carries on past failures. Exit code 1 means some items failed; they are in the report. Exit code 2 means it could not start: no `claude` on PATH, an unreadable plan, or bad `--include` / `--answers` / `--profile`. Say which, and how to fix it.

   No `python3`: do the same steps by hand, checking `claude plugin list --json` and `claude mcp list` first so nothing is installed twice. An item can have several parts; do each one it has whose own `when` (if any) the answers meet:
   - `plugins`: `claude plugin marketplace add <source> --scope user`, then `claude plugin install <plugin>@<marketplace> --scope user` (already installed: `claude plugin marketplace update` once, then `claude plugin update <plugin>@<marketplace> --scope user`). A plugin list of `{marketplace, plugins}` groups means plugins from several marketplaces.
   - `mcp` (one server or a list): `claude mcp add --scope user …`.
   - `cli`: the command for this system, unless its `check` command already succeeds.
   - `skills`: fetch exactly the pinned `ref` commit of the repo into `~/.claude/buildstrata/skill-repos/<owner>__<repo>` (never the latest), and link each listed folder into `~/.claude/skills/`.
   - `settings`: merge the listed keys into that JSON file (for example `"telemetry": false` in `~/.mwgrc`), keeping its other keys.
   - A marketplace that is already on the machine under the same name but from another repo: do not install from it; report it.
   Kinds `builtin`, `ci`, `ours` and `none` need nothing on the machine; kind `manual` only adds its steps to the end list.

2. **Report** from the JSON (`installed`, `updated`, `skipped`, `failed` as `{item, error}`, `manual`, `would_install` on a dry run), in this order, short:
   - Installed, updated, already there, failed (the error in one line each and what to try).
   - **Only you can do these**: the `manual` list, each with its exact command or link (sign-ins, the Chrome extension, a missing tool such as npm, telemetry opt-outs). It also holds steps for items that were already installed; keep them, since the person may not have done them yet. None of these were waited on.
   - "Restart Claude Code to load the new plugins."

To check a machine without changing it, use `buildstrata:doctor` instead.

## Rules

- **User level only.** Everything goes into the user's setup (`--scope user`). Never write `.mcp.json`, plugin lists or settings into a project repo; the repo keeps only its own files.
- **No questions, no pauses.** A sign-in, a browser step or an admin password goes on the end list; carry on with the rest.
- **Re-running is safe** and is how updates happen. Never uninstall or downgrade what the person already has.
- **Only the plan.** Do not install anything that is not in `install-set.json`, and never items with kind `none`. If the person wants something else, that is a change to `defaults/plugins.yaml`, not to this run.
- A company policy that blocks an install is a failure in the report, not something to work around.

## Common mistakes

| Mistake | Instead |
|---|---|
| Asking "should I also install X?" | Install what the plan and profile say; do not mention optional extras |
| Stopping at the first sign-in prompt | Put it on the end list and continue |
| Installing every conditional item "to be safe" | Pass the profile and let the script decide; `--include` only for items the person names |
| Adding MCP servers with the default (project/local) scope | Always `--scope user` |
| Running the script with the default 2-minute Bash timeout | 10-minute timeout, or run it in the background |
