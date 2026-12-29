# Stack packs

One folder per stack. A stack pack says how a project of that stack starts and how it is run, so every
stack gets the same running base ("our layer": CLAUDE.md, docs, ADRs, hooks, agents, Docker, CI, a health
check and a first test).

| How the project starts | Stacks (v1) |
|---|---|
| Official generator + our layer | Django, FastAPI, NestJS, Fastify, Rails, Laravel, Spring Boot (Java or Kotlin, by D1), ASP.NET Core; React with Vite, Vue with Vite, Next.js, Nuxt, Angular, SvelteKit, Shopify app; Flutter, React Native (Expo) |
| Our small starter template + our layer | Go, Rust (no official web-service generator found), native mobile |
| A pack Claude makes for that project, or by hand, + our layer | "Other" (any stack with no pack): `skills/bootstrap/references/made-packs.md`, [ADR 0047](../docs/adr/0047-a-part-with-no-starter-gets-a-project-pack.md) |

Format and build order: [ADR 0009](../docs/adr/0009-stack-pack-format-and-build-order.md). Each pack is a folder:

```
stack-packs/<stack>/
  pack.yaml          # matches (D2 / C2 option), toolchain floor, create (pinned generator argv,
                     # our template, or none), commands (install, dev, build, test, lint, format,
                     # typecheck, migrate), health (path, port)
  files/             # rendered by render.py: Dockerfile and .dockerignore (only when F11 asks for one per
                     # app), .gitignore, health route and first test where the generator has none,
                     # docs/stack-conventions.md for the project-conventions skill
```

## `pack.yaml` fields

`skills/bootstrap/scripts/packs.py` reads and checks every pack, and `scripts/check.py` (run by `scripts/check.sh`) calls it.
The top keys `id`, `matches`, `toolchain`, `create` and `commands` are required; `health` too, except in a mobile app pack (a mobile app is not a server, so it has no health route, no dev container and no Compose service). An unknown key is a problem.

| Key | Type | Meaning |
|---|---|---|
| `id` | string | Same as the folder name |
| `matches` | list of strings | D2, C2 or E2 option texts, copied exactly. One pack without `when` per option |
| `when` | condition | Optional (#22). The answers that pick this pack over the pack without `when` that serves the same option, in the grammar of `skills/bootstrap/scripts/conditions.py` over question ids (`pack.<name>` is refused: no pack is chosen yet; so are `always` and `never`). `spring-boot-kotlin` has `D1 = Kotlin`. `packs.pack_for` tries the packs with `when` first, by id, then the one without; every option of a pack with `when` needs a pack without it |
| `toolchain.name` | `python-uv`, `node-pnpm`, `ruby-bundler`, `java-maven`, `go`, `rust-cargo`, `flutter`, `php-composer`, `dotnet` or `native-mobile` | A pack made for one project may also use `mise` |
| `toolchain.tools`, `toolchain.manifest` | `{tool: version}`, relative file | `mise` only, required. The tools mise installs, at exact versions, and the file that shows the app exists |
| `toolchain.floor` | list of version strings | Lowest versions that work (see below). Quote two-part versions: `"3.11"` |
| `toolchain.commit` | 40-character commit SHA | `flutter` only, required. The commit behind the floor tag; generated CI clones the tag and fails if it is another commit |
| `toolchain.pnpm` | version string | `node-pnpm` only, required. The pnpm generated CI installs; `create.after` must write it with `npm pkg set packageManager=pnpm@<it>` |
| `toolchain.check` | argv | Prints the installed version. Stdout is read first, then stderr without the JVM's "Picked up " lines; the first dotted version number is compared with the floor (for `java-maven`, the number after `version "`, which may have no dot) |
| `create.kind` | `generator`, `template` or `none` | A `template` pack renders its whole starter from `files/` via `generate.py`, so it has no `run`, `after` or `cwd`. Its `starter` is not written over an app we did not write |
| `create.starter` | list of globs | Template only, optional. The app code among `files/` (paths as written in the repo, without `.tmpl`). Where the folder already has an app, these are left out; the other files are written as usual, so an existing file is kept. Left out: every file is the starter. Whether a part's starter was written or held back is recorded in the repo's manifest at first render, so changing the list later does not change it |
| `create.run` | list of argv | Generator only, required. Each argv pins a version: `==1.0`, `@1.0`, `_1.0`, or starts with `--version=1.0` or `bootVersion=1.0` (no other `...version=` key counts). A `flutter` pack's generator is the SDK (`flutter create`), pinned by `toolchain.floor` |
| `create.after` | list of argv | Generator only, optional |
| `create.edits` | list of `{file, find, replace, when}` | Generator only, optional. Text replacements in files the generator wrote, made in the temp folder after `after` and the extras, before the copy: for a setting the generator has no flag for (the Flutter pack's Android permission, `minSdk` from E9). `file` is a path in the generated project; every `find` in it becomes `replace`. A `find` the file does not have fails the part (nothing is copied), so a generator update that changes the file is noticed. `when` (optional) is a condition as in `create.extras`. No program runs for them |
| `create.cwd` | `parent` or `project` | Generator only, optional, default `parent`. Where `create.run` runs: `parent` is the temp folder, `project` is an empty `{name}` folder made in it first, for a generator that writes into the current folder. `create.after` always runs in `{name}` |
| `create.seed` | list of paths | Generator only, optional. Files from `files/` (not `.tmpl`) copied into `{name}` after `create.run` and before `create.after`, for settings those commands must see. The Nuxt pack seeds `pnpm-workspace.yaml`, so the lockfile `pnpm add` writes records its overrides; the SvelteKit pack also seeds the Tailwind `app.css` that shadcn-svelte's CLI starts from |
| `create.drop` | list of globs | Generated files that are not copied |
| `commands` | name to argv | `install`, `dev`, `build`, `test`, `lint`, `format`, `typecheck`, `migrate`, `e2e`. Leave out what the stack lacks. `e2e` runs the browser smoke test that `e2e.yml` runs when N2 includes it; its browser is installed in CI with `playwright install` |
| `health.path` | string | Starts with `/` |
| `health.port` | integer | |
| `config_check` | relative file | Optional. The starter's file that reads every setting from the environment at startup and refuses bad values (D17). The README names it, and says only the CI check of `.env.example` is left to do |
| `fixed` | list of one-line strings | Optional. What the pack sets whatever the answers say, such as a `/readyz` readiness check. The preview lists them with the health check (from `health`) under "Fixed by the stack packs", so the person can hold them against the requirements before approving (ADR 0040) |
| `bundle` | relative folder | Optional, a web pack only (H10, ADR 0030). Where the build writes the browser's JavaScript (`dist/assets`); the generated JS bundle size job measures it |
| `coverage.run` | argv | Optional block (#54, ADR 0015). Runs the unit tests once and writes a coverage report. Unlike other argv it may hold globs (`*`, `{`, `}`): it is always rendered with `shlex.join` |
| `coverage.report`, `coverage.format` | path, `cobertura`, `lcov`, `jacoco`, `go` or `simplecov` | Where the run writes its report, and its format. `skills/bootstrap/scripts/check_coverage.py` (generated as `scripts/check-coverage.py`) reads it |
| `coverage.all`, `coverage.logic`, `coverage.exclude` | lists of globs | The app's own code; where its logic lives (business logic, or hooks, utils and state); never counted (tests, entry points). `data/coverage-targets.yaml` says which of `all` and `logic` an answer measures. `coverage.prefix` (optional) goes before the report's file names (JaCoCo names packages, not paths) |
| `health.port_arg` | argv | Optional. The arguments that make `dev` listen on another port. At least one element contains `{port}`, alone or inside it (`127.0.0.1:{port}`) |

Templates read a pack as `{{pack.<name>}}` and `{{#if pack.<name> set}}`: `id`, `toolchain` (the toolchain
name), `health_path`, `health_port`, for `python-uv` `python_version` (the first floor entry, the Python uv installs), for `node-pnpm` `node_version` (the first floor entry) and `pnpm_version`, for
`ruby-bundler` `ruby_version`, for `java-maven` `java_version`, for `go` `go_version`, for `rust-cargo`
`rust_version` and for `flutter` `flutter_version` (each the first floor entry), and one per command the pack sets (`{{pack.test}}`). A pack's own `files/` always see its
values. The shared templates of a `kind: apps` repo see none of these, however many of its parts have a pack;
they see only `pack.parts`, which lists those apps (`apps/backend (FastAPI), ...`).

- **argv** is a list of strings, never a shell line. Each element matches `^[A-Za-z0-9_./:=@+,%-]+$`.
- **`{name}`** is the repo folder name (for an app of a `kind: apps` repo, the part kind such as `backend`),
  lower-cased, with every character outside `a-z0-9-` replaced by `-` and leading `-` stripped (nothing left: `app`). It is allowed only in `create.run`, and only as
  a whole element. With `create.cwd: parent`, the generator must write its project into a folder of that name.
- **Floor.** A found version passes if an entry has the same major and the found version is that entry or
  higher. It also passes if its major is higher than every entry's major.
- **Python floor.** A `python-uv` pack checks Python through uv, not the system `python3`, because uv picks the
  interpreter. Its `check` is `uv python list`, which prints every Python uv has or can download, highest first. So
  the check fails only when uv is missing or knows no Python at the floor. A Python that uv can only download passes
  on purpose: `uv sync` fetches it.
- **Drop.** A generator pack must list `AGENTS.md`, `.github/**`, `.claude/**`, `node_modules/**` and
  `.venv/**`, spelled like that.

A pack has no CI file: the shared `ci.yml` template is filled from the pack's `commands` and toolchain versions. It
names one pack: `nextjs` type-checks by building.

**Versions.** `pack.yaml` is the one place for a Node pack's Node and pnpm versions. CI reads them; `packageManager`
(which the Dockerfile's corepack and `pnpm/action-setup` read) is written from the same pnpm number, and
`packs.py` refuses a pack where the two differ. Change them together with `.github/workflows/stack-packs.yml`
(a test compares them). An app made by hand has no `packageManager` until you add it; a different one there makes
`pnpm/action-setup` fail. The Dockerfiles use `node:22-slim`.

**Base images.** Every `FROM` (and `COPY --from=` an image) in `files/Dockerfile.tmpl` is `image:tag@sha256:<digest>`, the image index digest that covers every platform (ADR 0011). A later stage may name an earlier one. Tags are literal, not placeholders, and the Ruby, Java, Go and Rust tags must equal `toolchain.floor` (a test checks both). `scripts/pin-base-images.py` refreshes the digests before a release.
Every pack ships a `.gitignore`: generation writes it before the generator runs, and it is not overwritten.
The Go pack serves "Gin / Echo / chi" and starts with Huma on the standard library's `net/http` router (OpenAPI 3.1 from the handlers' types).

Whatever a pack's `drop` says, `.claude/`, `.github/`, `.buildstrata/`, `.husky/`, `.git`, `AGENTS.md`, `CLAUDE.md`,
`.mcp.json`, `.pnpmfile.cjs` and `.pnpmfile.mjs` are never copied from a generator, at any depth, and no file the repo
already has is overwritten. Editor and container setup such as `.vscode/` and `.devcontainer/` is kept when a generator
writes it: review it like the rest of the app.

**What running a generator means.** It runs as you, with your environment variables (tokens included) and your network,
in a temp folder; the temp folder is not a sandbox. **Limits of the clean-up:** `stackpack.py` kills the generator's
process group, also after it exits normally. A process that starts its own session escapes that. The group is
signalled by number after the command has ended, so in a very small window a reused number could reach another
process. On Windows only the direct child is killed.

Some pack files are adapted from the generators' own templates: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
A new adapted file needs a header comment and a line there.

Bootstrap shows the exact generator commands and asks once before running any of them. A part that already has a
`pyproject.toml`, `package.json`, `manage.py`, `Gemfile`, `pom.xml`, `build.gradle`, `build.gradle.kts`, `go.mod`, `Cargo.toml` or `pubspec.yaml` is left alone (`app-exists`). When the person
says no, or the toolchain is missing, the repo still gets the pack's commands (hooks, CI, Makefile)
and a "start the app by hand" note. Packs are built in three batches: FastAPI, NestJS, Next.js; then
Django, Rails, Spring Boot, React with Vite; then the Go and Rust starters. All three are here:
`fastapi`, `nestjs`, `nextjs`, `django`, `rails`, `spring-boot`, `react-vite`, `go` and `rust`. The mobile packs `expo` and `flutter` (E2) came after them.

A stack is never marked down in the architecture comparison for lacking a pack.
