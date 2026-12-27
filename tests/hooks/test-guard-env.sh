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
run 0 "allows a test bracket"                  Bash  command   '[[ -f README.md ]] && echo ok'
run 2 "blocks nested braces"                   Grep  glob      "{$E,{a,b}}"
run 0 "allows a brace glob of sources"         Grep  glob      '*.{ts,tsx}'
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
