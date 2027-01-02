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
# DEFAULT_BRANCH, GITHUB_REPOSITORY, the gh CLI signed in (GH_TOKEN, with actions: read) and a checkout with the
# default branch's full history (actions/checkout with fetch-depth: 0), and IMAGE_RECORD_KEY, the production
# environment's key that signs each record (ADR 0053).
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
    if ! [[ "${IMAGE_RECORD_KEY:-}" =~ ^[0-9a-f]{64}$ ]]; then
      echo "::error title=No IMAGE_RECORD_KEY::A production rollback checks each record's signature with IMAGE_RECORD_KEY, a secret of the production environment (64 hex characters). Set it as docs/deploy.md says; nothing was rolled back."
      exit 1
    fi
    : "${GITHUB_REPOSITORY_ID:?}"
    # Whether a downloaded record carries production's signature over this commit, this app and its digest: only a
    # job of the production environment holds the key, so no branch run can make one (ADR 0053).
    signed() {  # <app> <zip>
      local digest mac want
      digest=$(unzip -p "$2" "$1" 2> /dev/null | tr -d '\n') || return 1
      mac=$(unzip -p "$2" "$1.mac" 2> /dev/null | tr -d '\n') || return 1
      want=$(printf 'buildstrata-image-record/1\n%s\nproduction\n%s\n%s\n%s\n' "$GITHUB_REPOSITORY_ID" "$COMMIT" "$1" "$digest" |
        openssl dgst -sha256 -mac HMAC -macopt "hexkey:$IMAGE_RECORD_KEY" -r | cut -d' ' -f1)
      [ -n "$mac" ] && [ "$mac" = "$want" ]
    }
    # Whether a commit is on the default branch, from its own history: no API call, so every record can be checked,
    # and no branch or tag name can pass for it. A shallow clone would wrongly say no, so it is refused. Asked once per
    # commit: many re-runs of one commit make many records of the same commit.
    branch_ref="refs/remotes/origin/$DEFAULT_BRANCH"
    if [ "$(git rev-parse --is-shallow-repository 2> /dev/null)" != false ] ||
      ! git rev-parse --verify --quiet "$branch_ref^{commit}" > /dev/null; then
      echo "::error title=No history of $DEFAULT_BRANCH::The rollback needs $DEFAULT_BRANCH's full history to check what production may run: check out with fetch-depth: 0."
      exit 1
    fi
    on_branch=" "
    off_branch=" "
    merged() {
      case "$on_branch" in *" $1 "*) return 0 ;; esac
      case "$off_branch" in *" $1 "*) return 1 ;; esac
      if git merge-base --is-ancestor "$1" "$branch_ref" 2> /dev/null; then
        on_branch="$on_branch$1 "
        return 0
      fi
      off_branch="$off_branch$1 "
      return 1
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
      # a tag or branch can take any name, and a release tag's run has the tag's name.
      # Every page (another branch's runs may make many artifacts of this name), read in full before any is trusted.
      # Every record's commit is checked against the history first, which is free, so records that anyone who can
      # push a branch can make never reach the cap. Of the rest, the newest 50 are asked whether their run is a deploy
      # (an API call each): a longer history would only run the job into the API rate limit.
      if ! listing=$(gh api --paginate "repos/$GITHUB_REPOSITORY/actions/artifacts?name=$name&per_page=100") ||
        ! all=$(printf '%s' "$listing" | jq -rs '[.[].artifacts[]
          | select(.expired == false and .workflow_run.head_repository_id == .workflow_run.repository_id)]
          | sort_by(.created_at) | reverse | .[] | "\(.id):\(.workflow_run.id):\(.workflow_run.head_sha)"'); then
        echo "::error title=Could not read the records::Could not read the artifacts named $name (the job needs actions: read). Nothing was rolled back; run it again."
        exit 1
      fi
      id=""
      checked=0
      total=0
      for candidate in $all; do
        run=${candidate#*:}
        merged "${run#*:}" || continue
        total=$((total + 1))
        [ "$checked" -lt 50 ] || continue
        checked=$((checked + 1))
        deploy_run "${run%%:*}" || continue
        # The checks above are a cheap filter; the signature is the proof. A record without it is skipped, loudly.
        zip="$work/$app-${candidate%%:*}.zip"
        if ! gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/${candidate%%:*}/zip" > "$zip"; then
          rm -f "$zip"
          echo "::warning title=Record not read::Could not download artifact ${candidate%%:*} of run ${run%%:*} ($name); it was not used."
          continue
        fi
        if signed "$app" "$zip"; then
          id=${candidate%%:*}
          break
        fi
        echo "::warning title=Record refused::Artifact ${candidate%%:*} of run ${run%%:*} ($name) has no valid production signature, so it was not used (ADR 0053)."
      done
      if [ -z "$id" ] && [ "$total" -gt 50 ]; then
        echo "::error title=No production image in the newest 50 records::None of the newest 50 of $total records of $app (artifact $name) made from $DEFAULT_BRANCH's commits came from a production deploy; older ones were not checked. Deploy that commit instead: gh workflow run deploy.yml -f environment=production -f ref=$COMMIT"
        exit 1
      fi
      if [ -z "$id" ]; then
        echo "::error title=No production image recorded::No production build of $COMMIT left a signed record of $app (artifact $name): it never reached production, its record expired, or it was made before records were signed. Deploy that commit instead: gh workflow run deploy.yml -f environment=production -f ref=$COMMIT"
        exit 1
      fi
      unzip -p "$zip" "$app" > "$work/$app"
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
