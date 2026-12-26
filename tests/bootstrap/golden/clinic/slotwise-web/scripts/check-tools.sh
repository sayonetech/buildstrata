#!/bin/sh
# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.
# It checks that each program setup needs is installed, and names every missing one with how to get it.
missing=0
need() { # program, what to print
  if ! command -v "$1" >/dev/null 2>&1; then
    [ "$missing" = 0 ] && echo "make setup needs programs that are not installed:"
    echo "  - $2"
    missing=1
  fi
}
need node 'Node.js: https://nodejs.org/en/download (Node.js 22.22.3 or 24.15.0 or later)'
need pnpm 'pnpm: npm install -g pnpm@12.30.1'
need lefthook 'Lefthook: npm install -g lefthook (or https://lefthook.dev/installation/)'
if [ "$missing" = 1 ]; then
  echo "Install them, then run make setup again."
  exit 1
fi
