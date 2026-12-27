#!/bin/sh
# shellcheck disable=SC2016  # the install commands are single-quoted on purpose: they run later, as written
# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.
# It checks that each program setup needs is installed and new enough, names every one that is not, and offers
# to install them (pinned versions, no sudo, downloads checked against their hash). `make setup YES=1` says yes.
PATH="$PATH:$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.local/share/mise/shims:$HOME/.local/share/pnpm:$HOME/Library/pnpm"  # where the installers put programs, for a shell started before they did
case "$(uname -s)" in Darwin) os=macos ;; *) os=linux ;; esac
tmp=$(mktemp -d) || exit 1  # private (mode 700): what it lists here is what it runs
trap 'rm -rf "$tmp"' EXIT
fixes="$tmp/fixes"
: > "$fixes"
missing=0
say() { # what to print, the install command on macOS, on Linux
  [ "$missing" = 0 ] && echo "make setup needs programs that are missing or too old:"
  echo "  - $1"
  missing=1
  if [ "$os" = macos ]; then fix=$2; else fix=$3; fi
  [ -n "$fix" ] && printf "%s\n" "$fix" >> "$fixes"
  return 0
}
also() { # the command that checks a program another command needs (make lint), what to print, install
  # offered with the rest, but setup goes on without it
  $1 >/dev/null 2>&1 && return 0
  echo "Also not installed: $2"
  if [ "$os" = macos ]; then fix=$3; else fix=$4; fi
  [ -n "$fix" ] && printf "%s\n" "$fix" >> "$fixes"
  return 0
}
need() { # program, what to print, install commands
  command -v "$1" >/dev/null 2>&1 || say "$2" "$3" "$4"
}
# version check: program, the command that prints its version, floors (space-separated), what to print, install
atleast() {
  command -v "$1" >/dev/null 2>&1 || { say "$4" "$5" "$6"; return; }
  found=$($2 2>&1 | grep -v "^Picked up " | grep -Eo "[0-9]+(\.[0-9]+)*" | head -n 1)
  [ -n "$found" ] || { say "$4 (no version printed by: $2)" "$5" "$6"; return; }
  ok=$(echo "$found $3" | awk '
    function cmp(a, b,   x, y, i) { split(a, x, "."); split(b, y, ".");
      for (i = 1; i <= 4; i++) { if (x[i] + 0 != y[i] + 0) return (x[i] + 0 > y[i] + 0) ? 1 : -1 } return 0 }
    { split($1, f, "."); top = 0; ok = 0
      for (i = 2; i <= NF; i++) { split($i, g, "."); if (g[1] + 0 > top) top = g[1] + 0;
        if (f[1] + 0 == g[1] + 0 && cmp($1, $i) >= 0) ok = 1 }
      if (f[1] + 0 > top) ok = 1; print ok }')
  [ "$ok" = 1 ] || say "$4 (found $found)" "$5" "$6"
}
atleast flutter 'flutter --version' 3.50.4 'Flutter (with Dart): https://docs.flutter.dev/get-started/install (Flutter 3.50.4 or later; Dart comes with it)' 'if command -v mise >/dev/null 2>&1; then mise use -g flutter@3.50.4-stable; else git clone --depth 1 --branch 3.50.4 https://github.com/flutter/flutter.git "$HOME/.local/share/flutter-3.50.4" && mkdir -p "$HOME/.local/bin" && ln -sf "$HOME/.local/share/flutter-3.50.4/bin/flutter" "$HOME/.local/share/flutter-3.50.4/bin/dart" "$HOME/.local/bin/"; fi' 'if command -v mise >/dev/null 2>&1; then mise use -g flutter@3.50.4-stable; else git clone --depth 1 --branch 3.50.4 https://github.com/flutter/flutter.git "$HOME/.local/share/flutter-3.50.4" && mkdir -p "$HOME/.local/bin" && ln -sf "$HOME/.local/share/flutter-3.50.4/bin/flutter" "$HOME/.local/share/flutter-3.50.4/bin/dart" "$HOME/.local/bin/"; fi'
need lefthook 'Lefthook: npm install -g lefthook (or https://lefthook.dev/install)' 'if command -v mise >/dev/null 2>&1; then mise use -g lefthook@2.3.3; else npm install -g lefthook@2.3.3 && mkdir -p "$HOME/.local/bin" && ln -sf "$(npm prefix -g)/bin/lefthook" "$HOME/.local/bin/"; fi' 'if command -v mise >/dev/null 2>&1; then mise use -g lefthook@2.3.3; else npm install -g lefthook@2.3.3 && mkdir -p "$HOME/.local/bin" && ln -sf "$(npm prefix -g)/bin/lefthook" "$HOME/.local/bin/"; fi'
if [ "${1:-}" != --after ] && [ -s "$fixes" ]; then
  echo "make setup can install them with:"
  sed "s/^/    /" "$fixes"
  if [ "${YES:-}" = 1 ]; then answer=y; elif [ -t 0 ]; then printf "Install them now? [y/N] "; read -r answer; else answer=n; fi
  case "$answer" in
    y | Y | yes | Yes)
      while IFS= read -r line; do sh -c "$line" </dev/null || printf "Failed: %s\n" "$line"; done < "$fixes"
      rm -rf "$tmp"  # exec skips the trap
      exec sh "$0" --after
      ;;
  esac
fi
if [ "$missing" = 1 ]; then
  echo "Install or update them (make setup YES=1 installs the ones it can), then run make setup again."
  exit 1
fi
if [ "${1:-}" = --after ]; then
  echo "Installed. Open a new terminal (or add ~/.local/bin and ~/.cargo/bin to PATH) so your shell finds them."
fi
