#!/usr/bin/env bash
# Checks that a deployed app answers (deploy.yml, rollback.yml): the backend's /readyz checks the database, the cache
# and the migrations; a web app's health path checks the app is up. Retries for about a minute while the new tasks start.
#
# Needs URL_VAR (APP_URL or WEB_URL: which variable holds the environment's base URL), that variable, and SMOKE_PATH.
set -euo pipefail

: "${URL_VAR:?}" "${SMOKE_PATH:?}"
case "$URL_VAR" in APP_URL | WEB_URL) ;; *) echo "URL_VAR must be APP_URL or WEB_URL" >&2; exit 2 ;; esac
base="${!URL_VAR:-}"
if [ -z "$base" ]; then
  echo "::error::Set the $URL_VAR variable for this environment (its https:// address) so the deploy can check the app (docs/deploy.md)."
  exit 1
fi
url="${base%/}$SMOKE_PATH"
echo "Checking $url"
curl --fail --silent --show-error --location --max-time 10 --retry 10 --retry-all-errors --retry-delay 6 --output /dev/null "$url"
echo "- Smoke check: $url answered" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
