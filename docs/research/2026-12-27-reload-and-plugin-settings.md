# After install: does loading plugins or their settings need a restart?
Date: 2026-12-27   Needs: install's report tells the person the least they must do to load what it installed, and never asks for a restart Claude Code does not need (review of PR #77).

## Findings
- `/reload-plugins` applies "pending plugin changes to the running session without restarting it"; pending changes include plugins installed, updated, enabled or disabled. Its summary counts skills, agents, hooks, plugin MCP servers and plugin LSP servers. When adding or removing a plugin MCP server or LSP tool would reset the prompt cache, the change waits for `/reload-plugins --force`. In non-interactive or remote sessions it does not connect plugin MCP servers; they come with the next session ([plugins/cli-reference](https://code.claude.com/docs/en/plugins/cli-reference.md), seen 2026-12-27).
- `claude plugin configure` (the shell form) prints "Configuration saved. Restart Claude Code to apply it." (same page, seen 2026-12-27).
- In the VS Code extension, after saving a plugin's options, "the open sessions reload their plugins and the plugins dialog shows **Restart Claude to apply plugin changes**" ([plugins/install](https://code.claude.com/docs/en/plugins/install.md), seen 2026-12-27).
- The in-session `/plugin configure` "Opens the plugin's userConfig dialog"; the page does not say whether the setting applies at once (cli-reference, seen 2026-12-27).
- An MCP server added with `claude mcp add` is not a plugin change, so `/reload-plugins` does not cover it.
- Skills: "Claude Code watches skill directories for file changes, except in bare mode. When you add, edit, or remove a skill under `~/.claude/skills/` … Claude Code picks up the change within the current session"; "If a new skill doesn't appear, run `/reload-skills`" ([skills](https://code.claude.com/docs/en/skills.md), seen 2026-12-27).

## Not verified
- Whether a setting saved through the in-session `/plugin configure` applies after `/reload-plugins` alone.
- Whether an MCP server added with `claude mcp add --scope user` connects in a session already running ([mcp](https://code.claude.com/docs/en/mcp.md) does not say, seen 2026-12-27).
- Whether a skill linked in as a symlink is detected live (the skills page says only that a personal skill folder can be a symlink).

## Recommendation
Install's first step for the person is `/reload-plugins`, with `--force` when it says it would reset the cache, and no restart. A plugin that lacks a setting gets its own step: `/plugin configure <plugin>`, and a restart only if Claude Code says the setting applies on restart. New skills need no step (live detection). For a server added with `claude mcp add`, the person checks `/mcp` and restarts only if it is missing. Only a run that installed a plugin gets the `/reload-plugins` step.
