#!/usr/bin/env bash
# The env guard must block every real .env file, at any depth, and allow the committed templates.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOOK="$REPO_ROOT/.claude/hooks/guard-env.py"
fail=0
E=".env"  # assembled at run time, so no command line here names a secret file
run() { # expected_exit description tool key value [key value]...
  local payload
  payload=$(python3 -I -c 'import json,sys; a=sys.argv; print(json.dumps({"tool_name":a[1],"tool_input":dict(zip(a[2::2],a[3::2]))}))' "${@:3}")
  set +e; echo "$payload" | python3 -I "$HOOK" >/dev/null 2>&1; local got=$?; set -e
  if [[ "$got" == "$1" ]]; then echo "  [PASS] $2"; else echo "  [FAIL] $2 (exit $got, expected $1)"; fail=1; fi
}
# The command in .claude/settings.json, as Claude Code runs it: without python3 on PATH it must block (exit 2), not
# fail open with 127 (#92, PR #111 review).
CMD=$(python3 -I -c 'import json,sys; hooks=json.load(open(sys.argv[1]))["hooks"]["PreToolUse"]; print(next(h["command"] for e in hooks for h in e["hooks"] if "guard-env" in h["command"]))' "$REPO_ROOT/.claude/settings.json")
via_settings() { # expected_exit description path_for_PATH
  set +e
  printf '%s' '{"tool_name":"Read","tool_input":{"file_path":"README.md"}}' | env -i PATH="$3" CLAUDE_PROJECT_DIR="$REPO_ROOT" /bin/sh -c "$CMD" >/dev/null 2>&1
  local got=$?
  set -e
  if [[ "$got" == "$1" ]]; then echo "  [PASS] $2"; else echo "  [FAIL] $2 (exit $got, expected $1)"; fail=1; fi
}
via_settings 2 "the settings command blocks when python3 is missing" "/nonexistent"
via_settings 0 "the settings command runs the hook when python3 is there" "$(dirname "$(command -v python3)"):/usr/bin:/bin"
STUB=$(mktemp -d)
printf '#!/bin/sh\nexit 1\n' >"$STUB/python3"
chmod +x "$STUB/python3"
via_settings 2 "the settings command blocks when python3 fails (exit 1)" "$STUB:/usr/bin:/bin"
rm -rf "$STUB"
run 2 "blocks reading the root env file"      Read  file_path "$REPO_ROOT/$E"
run 2 "blocks an unlisted env file (.prod)"    Read  file_path "$REPO_ROOT/$E.prod"
run 2 "blocks an env file in a subfolder"      Read  file_path "$REPO_ROOT/apps/api/$E.local"
run 2 "blocks grepping an env file"            Grep  path      "$REPO_ROOT/$E.production"
run 2 "blocks writing an env file"             Write file_path "$REPO_ROOT/$E"
run 0 "allows the example template"            Read  file_path "$REPO_ROOT/stack-packs/go/files/$E.example"
run 0 "allows editing the example template"    Edit  file_path "$REPO_ROOT/stack-packs/go/files/$E.example"
run 0 "allows a sample template"               Read  file_path "$REPO_ROOT/$E.sample"
run 0 "allows ordinary files"                  Read  file_path "$REPO_ROOT/README.md"
run 0 "allows a name that only starts alike"   Read  file_path "$REPO_ROOT/scripts/env_example.py"
run 2 "blocks another letter case"            Read  file_path "$REPO_ROOT/.ENV.LOCAL"
run 2 "blocks a grep glob of env files"        Grep  glob      "$E*"
run 2 "blocks a recursive grep glob"           Grep  glob      "**/$E*"
run 2 "blocks a brace grep glob"               Grep  glob      "{$E,x}"
run 2 "blocks a Glob search for env files"     Glob  pattern   "**/$E.*"
run 2 "blocks a literal glob of an unlisted name" Grep glob      "$E.staging"
run 2 "blocks a glob of unlisted names"        Grep  glob      "$E.q*"
run 2 "blocks a negated glob"                  Grep  glob      "!*.md"
run 2 "blocks an escaped glob"                 Grep  glob      '.en\v'
run 2 "blocks a class glob"                    Grep  glob      '.[^x]nv'
run 2 "blocks an escaped suffix glob"          Grep  glob      '*.q\a'
run 0 "allows a grep glob of Python files"     Grep  glob      "*.py"
run 2 "blocks a command naming an env file"    Bash  command   "head $E.local"
run 0 "allows a command naming the template"   Bash  command   "head $E.example"
run 0 "allows an ordinary command"             Bash  command   "git status"
run 2 "blocks bash -c naming one"              Bash  command   "bash -c 'cat $E'"
run 2 "blocks a quoted subshell"               Bash  command   "echo \"\$(cat $E.local)\""
run 2 "blocks python -c naming one"            Bash  command   "python3 -c \"open('$E')\""
run 2 "blocks git show of one"                 Bash  command   "git show HEAD:$E"
run 2 "blocks a shell class"                   Bash  command   'cat .en[v]'
run 2 "blocks a shell brace"                   Bash  command   'cat .{env,x}'
run 2 "blocks a negated shell class"           Bash  command   'cat .[^x]nv'
run 2 "blocks a POSIX shell class"             Bash  command   'cat .en[[:alpha:]]'
run 2 "blocks a class with a comma"            Bash  command   'cat .en[v,x]'
run 2 "blocks a glob of an unlisted name"      Bash  command   'cat .en?.staging'
run 2 "blocks a class with a leading ]"        Bash  command   'cat .[]e]nv'
run 2 "blocks a negated class with a ]"        Bash  command   'cat .[!]x]nv'
run 2 "blocks a ? where the dot goes"          Bash  command   'cat .env?staging'
run 2 "blocks two ? before a suffix"           Bash  command   'cat .en??staging'
run 2 "blocks a class where the dot goes"      Bash  command   'cat .env[.]qa'
run 2 "blocks a class with an escaped space"   Bash  command   'cat .en[v\ ]'
run 2 "blocks a class with an escaped ;"       Bash  command   'cat .en[v\;]'
run 2 "blocks a class with a quoted ("         Bash  command   'cat .en[v"("]'
run 0 "allows a glob of the template"          Bash  command   'cat .en?.example'
run 0 "allows a dot-led glob of another name"  Bash  command   'ls .git*'
run 2 "blocks classes that span a command"     Bash  command   "python3 -c \"a=[]; print(open('$E').read()); b=[]\""
run 2 "blocks a dot glob of everything"        Bash  command   'cat .*'
run 2 "blocks a * glob that spells env"        Bash  command   "find . -name '*env.staging'"
run 2 "blocks a ? glob that spells env"        Bash  command   "find . -name '?env.qa'"
run 2 "blocks four ?"                          Bash  command   "find . -name '????'"
run 0 "allows *.staging (a known gap: else *.md blocks too)" Bash command "find . -name '*.staging'"
run 0 "allows a shell glob of Markdown files"  Bash  command   'ls *.md'
run 2 "blocks find -name of one"               Bash  command   "find . -name '*env' -exec cat {} +"
run 2 "blocks grep --include of one"           Bash  command   "grep -r --include='?env' '' ."
run 0 "allows a test bracket"                  Bash  command   '[[ -f README.md ]] && echo ok'
run 2 "blocks nested braces"                   Grep  glob      "{$E,{a,b}}"
run 0 "allows a brace glob of sources"         Grep  glob      '*.{ts,tsx}'
many="a$(printf ',%s' {1..9})"  # three lists of ten alternatives: 1000 expansions, past the cap
run 2 "blocks a brace glob past the cap"       Grep  glob      "{$many}{$many}{$many,$E}"
# a hook that fails must block, not let the call through
set +e; echo 'not json' | python3 -I "$HOOK" >/dev/null 2>&1; got=$?; set -e
if [[ "$got" == 2 ]]; then echo "  [PASS] blocks when the hook itself fails"; else echo "  [FAIL] blocks when the hook itself fails (exit $got)"; fail=1; fi
# a symlink to a real env file, and a folder that holds one
tmp=$(mktemp -d); : > "$tmp/$E"; : > "$tmp/$E.qa"; ln -s "$tmp/$E" "$tmp/settings.txt"; mkdir "$tmp/clean"; : > "$tmp/clean/a.py"
run 2 "blocks a symlink to an env file"        Read  file_path "$tmp/settings.txt"
run 2 "blocks a grep over a folder with one"   Grep  path      "$tmp"
run 2 "blocks a glob that reaches one there"   Grep  path      "$tmp" glob "*.qa"
run 0 "allows a glob that reaches none there"  Grep  path      "$tmp" glob "*.py"
run 0 "allows a grep over a folder without"    Grep  path      "$tmp/clean"
mkdir -p "$tmp/nm/node_modules"; : > "$tmp/nm/node_modules/$E"
run 2 "blocks a grep that reaches node_modules" Grep path      "$tmp/nm"
rm -rf "$tmp"
exit $fail
