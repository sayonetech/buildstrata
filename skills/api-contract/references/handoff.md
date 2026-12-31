# Handoff commands (ADR 0052)

Pin each tool to the version the project already uses; the versions below were current on 2026-12-31 (research
note `docs/research/2026-12-31-api-contract-tools.md`). Never install a tool by an unpinned or unscoped name.

## The last approved version (owner repo)

```bash
git fetch --tags
git tag --list 'api-v*' --sort=-v:refname | head -1
```

CI needs the tags too (a full fetch, or `fetch-depth: 0` in GitHub Actions). No tag yet: this is the first
contract; skip the breaking-change check and `--previous`.

## Breaking-change check (owner repo, and its CI)

```bash
npx --yes @oasdiff/oasdiff@1.46.0 breaking "api-v<last>:openapi.yaml" openapi.yaml \
  --fail-on MISSING-VERSION-BUMP --deprecation-days-stable=180
```

`--deprecation-days-stable=180` is the six-month notice of D15's URL option; drop it for the header option and for
no versioning. `MISSING-VERSION-BUMP` passes any break once the major version went up, so read the list it prints:
under the URL option, no break may land in an existing path. The unscoped `oasdiff` npm name is a placeholder:
never install it. The Go binary (`oasdiff` from its releases) takes the same arguments.

## Mock server (any repo)

```bash
SCARF_ANALYTICS=false npx --yes @stoplight/prism-cli@5.16.0 mock contracts/<owner>/openapi.yaml
```

Prism 5.16.0 declares Node 24.18 or later; on an older Node it may warn or fail, so say which Node ran it. In the
owner repo, point it at `openapi.yaml`. `SCARF_ANALYTICS=false` turns off the tool's install-time analytics.

## Clients (each consumer repo, from its pinned copy)

| Consumer stack | Generator (pin) | Command |
|---|---|---|
| TypeScript (any web stack, React Native) | orval 8.57.0 or later, pinned exact | `npx --yes orval@8.57.0 --input contracts/<owner>/openapi.yaml --output src/api/<owner>.ts` |
| Flutter | swagger_parser 2.5.1, a dev dependency | `dart run swagger_parser` with `schema_path: contracts/<owner>/openapi.yaml` in its config |
| Swift | Swift OpenAPI Generator 1.14.4 | the package plugin, with `openapi.yaml` and `openapi-generator-config.yaml` in the target |
| Kotlin | openapi-generator 7.29.0 (wrapper 2.45.0, version in a committed `openapitools.json`; needs JDK 11+) | `npx --yes @openapitools/openapi-generator-cli@2.45.0 generate -g kotlin -i contracts/<owner>/openapi.yaml -o build/<owner>` |

Generated clients are rebuilt from the copy, never edited by hand. orval reads only the owner's approved, tagged
contract; keep it at or above 8.57.0, because its past advisories were about untrusted specs.

## The copy and its lock (each consumer repo)

```bash
python3 -I <skill>/scripts/contract_check.py fetch <owner> <owner repo url> api-v<version>
cp <skill>/scripts/contract_check.py scripts/contract_check.py   # once, so CI has it
python3 -I scripts/contract_check.py verify                       # in CI
```

The repo is an https or ssh URL (or a local path while trying it out) with no token in it; use a git credential
helper. `fetch` writes `contracts/<owner>/openapi.yaml`, `contracts/.gitattributes` (keeps the bytes as fetched on
Windows) and an entry in `contracts/lock.json` (repo, tag, commit, sha256), and refuses a tag that now points at
another commit. `verify` fails when a copy has no entry or no longer matches it. It catches edits to a copy, not a
lock rewritten along with it: review lock changes in pull requests.

## The API changelog (owner repo, `CHANGELOG-api.md`)

```markdown
## 1.3.0 (2026-12-31)

- Added `POST /v1/bookings/{id}/cancel` (web, mobile: new client call).
```

One entry per version, newest first, each line saying what changed and which consumer must act. Keep it apart from
`CHANGELOG.md`, which release-please writes for app releases.
