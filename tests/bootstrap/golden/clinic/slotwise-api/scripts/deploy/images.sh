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
case "$PREFIX" in "" | *[!A-Za-z0-9.:/_-]*) echo "::error::not a registry: $PREFIX"; exit 2 ;; esac
apps="backend"
mkdir -p "$OUT"

# One digest from a file: exactly one line, sha256 and 64 hex characters.
digest_of() {  # <file> <app>
  local digest
  if [ ! -f "$1" ] || [ "$(wc -l < "$1")" -gt 1 ]; then
    echo "::error::No digest recorded for $2."
    return 1
  fi
  digest=$(tr -d '\n' < "$1")
  if ! [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "::error::Not an image digest for $2: $digest"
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
      echo "::error::Not a full commit SHA: $COMMIT"
      exit 1
    fi
    # Whether a commit is on the default branch (the compare API: the branch is ahead of it, or is it). Asked once per
    # commit: many re-runs of one commit make many records of the same commit.
    on_branch=" "
    off_branch=" "
    merged() {
      case "$on_branch" in *" $1 "*) return 0 ;; esac
      case "$off_branch" in *" $1 "*) return 1 ;; esac
      case "$(gh api "repos/$GITHUB_REPOSITORY/compare/$1...$DEFAULT_BRANCH" --jq .status 2> /dev/null)" in
        ahead | identical) on_branch="$on_branch$1 "; return 0 ;;
        *) off_branch="$off_branch$1 "; return 1 ;;
      esac
    }
    # Whether a run is a deploy: started by a push, by hand or after CI, from one of the workflows that deploy. A pull
    # request's run executes its merge ref, whatever its head_sha, so it never counts. A run that cannot be read does
    # not either.
    deploy_run() {
      local run event path
      run=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$1" --jq '"\(.event) \(.path)"' 2> /dev/null) || return 1
      event=${run%% *}
      path=${run#* }
      path=${path%%@*}
      case "$event" in push | workflow_dispatch | workflow_run) ;; *) return 1 ;; esac
      case "$path" in
        .github/workflows/deploy.yml | .github/workflows/deploy-main.yml | .github/workflows/deploy-production.yml | .github/workflows/release.yml) return 0 ;;
        *) return 1 ;;
      esac
    }
    if ! merged "$COMMIT"; then
      echo "::error title=Commit not on $DEFAULT_BRANCH::$COMMIT is not on $DEFAULT_BRANCH; only merged commits roll back to production."
      exit 1
    fi
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    for app in $apps; do
      name="image-production-$COMMIT-$app"
      # Only a record made by a deploy run of the default branch's own code counts: the run's commit (its workflow and
      # scripts; deploy.yml runs no script of the ref it deploys) must be on the branch. Its head_branch is no proof:
      # a tag named after the branch has it too, and a release tag's run has the tag's name.
      # Every page (another branch's runs may make many artifacts of this name), read in full before any is trusted.
      # Then only the newest 50 are checked (each costs an API call): a longer history would only run the job into
      # the API rate limit, and the record that counts is a recent one.
      if ! listing=$(gh api --paginate "repos/$GITHUB_REPOSITORY/actions/artifacts?name=$name&per_page=100") ||
        ! candidates=$(printf '%s' "$listing" | jq -rs '[.[].artifacts[]
          | select(.expired == false and .workflow_run.head_repository_id == .workflow_run.repository_id)]
          | sort_by(.created_at) | reverse | .[:50][] | "\(.id):\(.workflow_run.id):\(.workflow_run.head_sha)"'); then
        echo "::error title=Could not read the records::Could not read the artifacts named $name (the job needs actions: read). Nothing was rolled back; run it again."
        exit 1
      fi
      id=""
      for candidate in $candidates; do
        run=${candidate#*:}
        if deploy_run "${run%%:*}" && merged "${run#*:}"; then
          id=${candidate%%:*}
          break
        fi
      done
      if [ -z "$id" ]; then
        echo "::error title=No production image recorded::No production build of $COMMIT recorded the digest of $app (artifact $name): it never reached production, or its record expired. Deploy that commit instead: gh workflow run deploy.yml -f environment=production -f ref=$COMMIT"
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
      echo "::error::Not an image tag: $TAG"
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
