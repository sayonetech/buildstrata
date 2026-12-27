#!/bin/sh
# The app with live reload, on port 8000 (or PORT) with the dev profile (.env read). DevTools restarts the app when
# target/classes changes; an IDE compiles on save, and for a terminal or Docker this loop recompiles when a file
# under src/main changes. With an IDE that builds on save, `./mvnw spring-boot:run` alone does the same.
set -eu
./mvnw -B -q compile
(
  stamp=target/.dev-compiled
  touch "$stamp"
  while sleep 1; do
    if [ -n "$(find src/main -newer "$stamp" -type f | head -n 1)" ]; then
      touch "$stamp"
      ./mvnw -B -q -o compile || echo "dev.sh: compile failed; fix it and save again" >&2
    fi
  done
) &
exec ./mvnw -B spring-boot:run
