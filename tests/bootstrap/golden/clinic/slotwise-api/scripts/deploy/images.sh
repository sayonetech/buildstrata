#!/usr/bin/env bash
# The image each app of this repo (backend) gets, as one file per app in $OUT holding its full reference
# (deploy.yml, rollback.yml; ADR 0048 of Buildstrata). Production runs only a digest its own build recorded,
# never a tag:
#
#   scripts/deploy/images.sh built       $DIGESTS/<app> holds the digest this run's build of <app> pushed (deploy.yml)
#   scripts/deploy/images.sh recorded    the digests the default branch's own production build of $COMMIT recorded
#                                        (artifacts image-production-<commit>-<app>; a production rollback)
#   scripts/deploy/images.sh tagged      the image tagged $TAG (a rollback of another environment)
#
# Needs PREFIX (the registry and project: <registry>/slotwise) and OUT; `recorded` also needs COMMIT,
# DEFAULT_BRANCH, GITHUB_REPOSITORY and the gh CLI signed in (GH_TOKEN, with actions: read).
set -euo pipefail

action="${1:?usage: scripts/deploy/images.sh built|recorded|tagged}"
: "${PREFIX:?}" "${OUT:?}"
case "$PREFIX" in "" | *[!A-Za-z0-9.:/_-]*) echo "::error::not a registry: $PREFIX" >&2; exit 2 ;; esac
apps="backend"
mkdir -p "$OUT"

# One digest from a file: exactly one line, sha256 and 64 hex characters.
digest_of() {  # <file> <app>
  local digest
  if [ ! -f "$1" ] || [ "$(wc -l < "$1")" -gt 1 ]; then
    echo "::error::No digest recorded for $2." >&2
    return 1
  fi
  digest=$(tr -d '\n' < "$1")
  if ! [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "::error::Not an image digest for $2: $digest" >&2
    return 1
  fi
  printf '%s' "$digest"
}

case "$action" in
  built)
    : "${DIGESTS:?}"
    for app in $apps; do
      digest=$(digest_of "$DIGESTS/$app" "$app")
      printf '%s\n' "$PREFIX-$app@$digest" > "$OUT/$app"
    done
    ;;
  recorded)
    : "${COMMIT:?}" "${DEFAULT_BRANCH:?}" "${GITHUB_REPOSITORY:?}"
    if ! [[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]]; then
      echo "::error::Not a full commit SHA: $COMMIT" >&2
      exit 1
    fi
    # head_branch below is only a ref name: a tag named after the default branch has it too, for code that was
    # never merged. So the commit must be on the default branch, and the record's run must have built that commit:
    # then the run executed merged code.
    status=$(gh api "repos/$GITHUB_REPOSITORY/compare/$COMMIT...$DEFAULT_BRANCH" --jq .status)
    case "$status" in
      ahead | identical) ;;
      *)
        echo "::error title=Commit not on $DEFAULT_BRANCH::$COMMIT is not on $DEFAULT_BRANCH (compare: ${status:-no answer}); only merged commits roll back to production." >&2
        exit 1
        ;;
    esac
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    for app in $apps; do
      name="image-production-$COMMIT-$app"
      # Only a record made by a run on the default branch of this repository counts: only merged code runs there,
      # and staging's cloud role cannot write a GitHub artifact at all.
      id=$(gh api "repos/$GITHUB_REPOSITORY/actions/artifacts?name=$name&per_page=100" |
        jq -r --arg branch "$DEFAULT_BRANCH" --arg sha "$COMMIT" '[.artifacts[]
          | select(.expired == false and .workflow_run.head_branch == $branch and .workflow_run.head_sha == $sha
                   and .workflow_run.head_repository_id == .workflow_run.repository_id)]
          | sort_by(.created_at) | last | .id // empty')
      if [ -z "$id" ]; then
        echo "::error title=No production image recorded::No production build of $COMMIT recorded the digest of $app (artifact $name): it never reached production, or its record expired. Deploy that commit instead: gh workflow run deploy.yml -f environment=production -f ref=$COMMIT" >&2
        exit 1
      fi
      gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/$id/zip" > "$work/$app.zip"
      unzip -p "$work/$app.zip" "$app" > "$work/$app"
      digest=$(digest_of "$work/$app" "$app")
      printf '%s\n' "$PREFIX-$app@$digest" > "$OUT/$app"
    done
    ;;
  tagged)
    : "${TAG:?}"
    if ! [[ "$TAG" =~ ^[A-Za-z0-9._-]{1,128}$ ]]; then
      echo "::error::Not an image tag: $TAG" >&2
      exit 1
    fi
    for app in $apps; do
      printf '%s\n' "$PREFIX-$app:$TAG" > "$OUT/$app"
    done
    ;;
  *)
    echo "unknown step: $action" >&2
    exit 2
    ;;
esac
for app in $apps; do
  echo "- $app: \`$(cat "$OUT/$app")\`"
done
