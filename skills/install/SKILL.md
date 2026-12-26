---
name: install
description: Use when a developer sets up a machine for Buildstrata, wants Buildstrata's tools installed, updated or repaired ("update my buildstrata plugins", "set up everything buildstrata needs"), runs a project's setup command, or a project profile has just been approved and its extra tools are missing. Not for adding one library to a project's code or debugging a single MCP server.
---

# Install

Install everything Buildstrata works with into the developer's own Claude Code setup: the core set for this user and every project on the machine; language and framework plugins and MCP servers so they load only in the project's generated repos. **Ask nothing.** The person asked for an install; questions would turn a one-command setup into a form. Decide from the files, act, and report once at the end.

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

   - Project-only items go into the repos the profile's `repos` list (run from the workspace), or into the repo a profile copy sits in (`make setup`). Which part a repo holds (backend, web, mobile) comes from its `.buildstrata/manifest.json` (`repo.kind`, which bootstrap's generate records) or, in the workspace, the profile entry for that exact path; never from the folder's name. A repo with neither gets no project-only items, with a line on the "Only you can do these" list, until generate runs again. Before the repos exist the items go on that list too: `make setup` in each repo installs them later. An item whose `requires` the machine lacks (the Xcode plugin off a Mac) is skipped with a line there as well.
   - `--include <id>` on a project-only item still installs it only into the repos, and only for this run.
   - The core set (`"when": "always"`) always installs. With `--profile`, the script also installs every item whose `when` the profile's `answers` meet, a draft profile included: the tools are harmless and save time later. No profile in the folder: leave `--profile` out and only the core set installs. Never guess an answer the profile does not hold.
   - If it says `--profile` needs PyYAML, run it as `uv run --no-project --with pyyaml python3 <script> --profile project-profile.yaml --json`, or install PyYAML (`python3 -m pip install --user pyyaml`) and run it again. `--answers '<json>'` installs only the user-level set: with no profile there are no repos, so every project-only item is left out. Never use `--answers` when the profile lists `repos`.
   - `--include <ids>` adds items by id. Use it only when the person names an item, for example one whose `when` is `never` (optional).
   - `--dry-run` shows what would be installed and changes nothing.

   What is already installed is updated, not reinstalled: plugins through `claude plugin update`, skill checkouts with `git pull`. MCP servers and CLIs that exist are left alone. It carries on past failures. Exit code 1 means some items failed; they are in the report. Exit code 2 means it could not start: no `claude` on PATH, an unreadable plan, or bad `--include` / `--answers` / `--profile`. Say which, and how to fix it.

   No `python3`: do the same steps by hand, checking `claude plugin list --json` and `claude mcp list` first so nothing is installed twice. An item can have several parts; do each one it has whose own `when` (if any) the answers meet:
   - An item with `project`: if the machine lacks its `requires`, skip it with an end-list line. Otherwise, for each repo in the profile's `repos` that holds a part whose `project` condition the answers meet (an `apps` repo holds the backend, plus web if C1 = Yes and mobile if E1 = Yes), run its plugin and MCP commands (install and update) inside that repo with `--scope local` instead of `--scope user`, and add `/.claude/settings.local.json` to the repo's `.git/info/exclude`. Link its skills into `<repo>/.claude/skills/` and list each in `.git/info/exclude` too. The marketplace is still added with `--scope user`; CLI parts are installed once per machine. No repo yet: put it on the end list (`make setup` in each repo later). The script treats the profile's repo paths as data: a path that is absolute, has `..`, `.git` or a leading `-`, or resolves outside the workspace is refused (failed), a folder without `.buildstrata/manifest.json` goes on the end list, and it never writes through a repo's `.claude`, `.claude/skills`, `.git`, `.git/info` or `.git/info/exclude` when that is a symlink.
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
   - "Restart Claude Code to load the new plugins." For project-only items: "Open or restart Claude Code in each repo."

To check a machine without changing it, use `buildstrata:doctor` instead.

## Rules

- **User level, except language and framework items.** The core set and everything else goes into the user's setup (`--scope user`). Items with a `project` mapping in the plan (language and framework plugins, ADR 0014) are project-only: the script enables their plugins and MCP servers with `--scope local` inside each generated repo that holds the part they serve (backend, web, mobile), so they load there and nowhere else. Two things are still machine-wide: the marketplace is registered user-wide (`claude plugin marketplace add --scope user`; a catalogue, it loads nothing), and a CLI part (a language server) is a program installed once per machine. Claude Code records local-scope plugins in the repo's `.claude/settings.local.json` and local MCP servers in `~/.claude.json`; a pinned skill is a link in the repo's `.claude/skills/`. The script lists the settings file and the links in the repo's git exclude file (`git rev-parse --git-path info/exclude`, so worktrees and submodules work), so none of it is committed. Never write `.mcp.json`, `.claude/settings.json` or plugin lists into a repo by hand.
- **No questions, no pauses.** A sign-in, a browser step or an admin password goes on the end list; carry on with the rest.
- **Re-running is safe** and is how updates happen. Never uninstall or downgrade what the person already has. The script lists leftovers on the end list with their command instead: a plugin an earlier run installed user-wide that is now project-only or retired (Flutter, Expo, NestJS, golang-backend-skills: `claude plugin uninstall <id> --scope user`), and a repo-local plugin the answers no longer call for (`claude plugin uninstall <id> --scope local`, run in that repo).
- **Only the plan.** Do not install anything that is not in `install-set.json`, and never items with kind `none`. If the person wants something else, that is a change to `defaults/plugins.yaml`, not to this run.
- A company policy that blocks an install is a failure in the report, not something to work around.

## Common mistakes

| Mistake | Instead |
|---|---|
| Asking "should I also install X?" | Install what the plan and profile say; do not mention optional extras |
| Stopping at the first sign-in prompt | Put it on the end list and continue |
| Installing every conditional item "to be safe" | Pass the profile and let the script decide; `--include` only for items the person names |
| Adding MCP servers with the default (local) scope for a user-level item | `--scope user`; only items with `project` use `--scope local`, inside the repo |
| Installing a language plugin user-wide "so it is ready" | It loads in every project then; leave it to the repos (`make setup`) |
| The person asks for a language plugin user-wide | This skill does not: it would load in every project. Say so, and give them `claude plugin install <plugin>@<marketplace> --scope user` to run themselves |
| Running the script with the default 2-minute Bash timeout | 10-minute timeout, or run it in the background |
