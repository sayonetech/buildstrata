#!/bin/sh
# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.
# It checks that each program setup needs is installed and new enough, and names every one that is not with
# how to get it.
missing=0
say() {
  [ "$missing" = 0 ] && echo "make setup needs programs that are missing or too old:"
  echo "  - $1"
  missing=1
}
need() { # program, what to print
  command -v "$1" >/dev/null 2>&1 || say "$2"
}
# version check: program, the command that prints its version, floors (space-separated), what to print
atleast() {
  command -v "$1" >/dev/null 2>&1 || { say "$4"; return; }
  found=$($2 2>&1 | grep -v "^Picked up " | grep -Eo "[0-9]+(\.[0-9]+)*" | head -n 1)
  [ -n "$found" ] || { say "$4 (no version printed by: $2)"; return; }
  ok=$(echo "$found $3" | awk '
    function cmp(a, b,   x, y, i) { split(a, x, "."); split(b, y, ".");
      for (i = 1; i <= 4; i++) { if (x[i] + 0 != y[i] + 0) return (x[i] + 0 > y[i] + 0) ? 1 : -1 } return 0 }
    { split($1, f, "."); top = 0; ok = 0
      for (i = 2; i <= NF; i++) { split($i, g, "."); if (g[1] + 0 > top) top = g[1] + 0;
        if (f[1] + 0 == g[1] + 0 && cmp($1, $i) >= 0) ok = 1 }
      if (f[1] + 0 > top) ok = 1; print ok }')
  [ "$ok" = 1 ] || say "$4 (found $found)"
}
atleast node 'node --version' '22.22.3 24.15.0' 'Node.js: https://nodejs.org/en/download (Node.js 22.22.3 or 24.15.0 or later)'
atleast pnpm 'pnpm --version' 12.30.1 'pnpm: npm install -g pnpm@12.30.1'
need lefthook 'Lefthook: npm install -g lefthook (or https://lefthook.dev/install)'
if [ "$missing" = 1 ]; then
  echo "Install or update them, then run make setup again."
  exit 1
fi
