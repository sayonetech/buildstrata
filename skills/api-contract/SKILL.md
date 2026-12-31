---
name: api-contract
description: Use when a feature adds or changes an API endpoint that another repo, app or service calls (its spec's Touches line includes API and it has consumers), before any backend, web or mobile code for it; when asked to change, version, mock or hand off an API contract or openapi.yaml; or "just add the field on both sides, we'll sort the contract later". Not for an endpoint only its own repo calls, and not for checking consumer calls against the contract in CI (the api-contract-checker agent).
---

# API contract

When the backend, the web app and the mobile app each read the same endpoint differently, the bug shows up only once
all three are built. This skill makes the contract the first thing written for an API change, approved by the repo
that serves it and by each repo that calls it, then hands the callers what they need to build in parallel: the
version, a mock server, typed clients and a changelog entry (workflow step 2c, ADR 0052). It runs after the spec is
approved and before `superpowers:writing-plans`.

## Steps

1. **Scope.** Read the spec, `project-profile.yaml` (B4 the API style, D15 the versioning rule, D16 the error format,
   H6 the contract tests) and the repos it names. No consumer outside this repo: say so and stop (the plan covers
   it). The spec must name its callers on a `Consumers:` line; missing, add it and show the person. A non-REST API
   (B4 without OpenAPI): these tools do not apply; write the change in the repo's own schema file, get the approvals
   in step 6, and skip the commands in steps 3, 5 and 7.
2. **Write the change** in the owner repo's `openapi.yaml` only (the repo that serves the API owns it; consumers ask
   for changes, never edit it). Keep OpenAPI 3.1 and the error format D16 names. Most backend packs generate
   `openapi.yaml` from code and a drift test fails when the two differ: set `info.version` where the code sets it
   (`docs/stack-conventions.md` says where), and the server work must regenerate exactly the tagged file. If it
   cannot, that is a new contract change, approved again.
3. **Breaking or not.** Run the pinned oasdiff against the last `api-v*` tag (`references/handoff.md`). Read its
   list, not only its exit code. A breaking change follows D15: the URL option puts it in a new path version
   (`/v2`) and keeps the old path with deprecation headers and an `x-sunset` at least six months away (a break
   inside the old path is never allowed, even with a major bump); the header option adds a header version and keeps
   the old one until every caller has moved; no versioning needs every consumer's yes before merge. If oasdiff
   cannot run, say the check did not run; never call the change non-breaking without it.
4. **Version and changelog.** Bump `info.version` (major for breaking, minor for additions, patch for fixes) and add
   a `## <version> (<date>)` entry to the owner repo's `CHANGELOG-api.md`, listing each change and who must act.
   (`CHANGELOG.md` belongs to release-please and app versions.)
5. **Check:** `python3 -I <this skill's folder>/scripts/contract_check.py owner --spec <spec> --contract openapi.yaml
   --changelog CHANGELOG-api.md --previous <last tagged version>` (on Windows, `py` for `python3`; omit
   `--previous` for a first contract). Fix until it exits 0; if it cannot run, say so.
6. **Approval is theirs.** Show the diff, the oasdiff result and the changelog entry to the owner and to each
   consumer on `Consumers:`, and ask each with AskUserQuestion (plain text if it is missing). Only that repo's
   people can approve for it: silence, "your call", or the developer approving for a team that is not here is not
   a yes. Leave the diff for them and stop. Record each yes (who, date) under `Consumers:` in the spec. No code on
   either side before every yes.
7. **Hand off,** once approved: commit the contract on the owner's branch, tag that commit `api-v<version>` and ask
   before pushing the tag (consumers cannot fetch an unpushed tag). In each consumer repo, run
   `python3 -I <this skill's folder>/scripts/contract_check.py fetch <owner> <owner repo> api-v<version>`, copy that
   script to the consumer's `scripts/contract_check.py` once, add its `verify` to CI, and generate the client with
   the stack's generator. Give everyone the Prism mock command. `references/handoff.md` has each command and pin.
8. **Plan order.** Tell `superpowers:writing-plans` the order: the contract tag, then server and consumers in
   parallel against the mock, then one end-to-end check across the repos.

## Common mistakes

| Mistake | Instead |
|---|---|
| Changing the consumer's copy of the contract | Ask the owner; fetch the new tag |
| "Additive, so not breaking" without running oasdiff | Run it; a new required field breaks old callers |
| Renaming a field in `/v1` because the major version went up | Under D15's URL option, the break goes in `/v2`; `/v1` keeps working |
| Code before every named consumer approved | The contract waits for each yes; code waits for the contract |
| A hand-written client "for now" | Generate it from the tagged contract, so it cannot drift |
| Skipping the changelog because the diff is small | Consumers read the changelog, not the diff |
