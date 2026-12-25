# Stack packs batch 2 (Django, Rails, Spring Boot, React + Vite) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add four tested stack packs (Django, Rails, Spring Boot, React + Vite) on top of the batch 1 machinery, so these stacks get the same running base: a health check, a first test, a Dockerfile, CI commands, and a generator run after the person agrees.

**Architecture:** Batch 1 (PR #20) built the loader (`skills/bootstrap/scripts/packs.py`), the runner (`stackpack.py`), pack values in templates, and the smoke test (`tests/stackpacks/smoke.py`). Batch 2 adds two toolchains (`ruby-bundler`, `java-maven`) and two optional pack fields (`create.cwd`, `health.port_arg`). It also makes the CI template's build-as-typecheck job generic, then adds the four packs. Django and React + Vite reuse the `python-uv` and `node-pnpm` toolchains.

**Tech Stack:** Python 3 (stdlib + PyYAML), `render.py` templates, GitHub Actions, uv, pnpm, Ruby/Bundler, Maven wrapper, Docker.

**Spec:** `docs/adr/0009-stack-pack-format-and-build-order.md`, with facts from `docs/research/2026-12-25-stack-packs.md`. Batch 1 plan for patterns: `docs/superpowers/plans/2026-12-25-stack-packs-batch-1.md`.

## Global Constraints

- Generator pins (research note, seen 2026-12-25): Django `6.1.4`, Rails `8.1.4.1` (Ruby ≥3.2), Spring Boot `4.2.1` via start.spring.io (Java ≥17), `create-vite@9.4.2` (Vite 8.4.6), Vitest `5.1.2`, pnpm `12.30.1`.
- Node floor for every Node-based pack: `22.22.3`, or `24.15` on the 24 line.
- **Our layer wins.** Pass every generator flag that turns off files our layer writes. For Rails: `--skip-ci --skip-docker --skip-kamal`. A repo never ends up with two CI workflows or two sets of agent rules. `drop` always holds `AGENTS.md`, `.github/**`, `.claude/**`, `node_modules/**`, `.venv/**` (`DROP_ALWAYS`).
- **Ask first.** Generators run only through `stackpack.py run --yes`, after bootstrap's single question. Generating never installs packages. Installed files are never copied into a repo.
- Every `create.run` argv pins a version; every argv element matches `SAFE` (no shell syntax). No `shell=True`.
- Every GitHub Action is pinned to a commit SHA, with the version in a comment.
- Repo rules: CLAUDE.md. Option text is copied from `data/questionnaire.yaml`, never paraphrased: D2 `"Django"`, `"Ruby on Rails"`, `"Spring Boot"`; C2 `"React + Vite SPA"`. Commits are signed off (`git commit -s`) and use Conventional Commits. Never edit versions or CHANGELOG.md.
- `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .` pass at the end of every task.
- Third-party generators run only in a scratch folder outside the repo (Task 1) or through `stackpack.py` and the smoke test.

## Rulings in this plan (the maintainer confirms them at PR review)

1. **Two new optional fields** extend the ADR 0009 format:
   - `create.cwd: parent | project` (default `parent`). With `project`, `stackpack.py` creates `<tmp>/{name}` first and runs `create.run` inside it. Django needs this, because `startproject` rejects hyphenated names, and so does the Spring zip download.
   - `health.port_arg`: an argv list where `{port}` is replaced with the port. The smoke test appends it to `dev` when it picks a non-default port. FastAPI moves to it, which replaces the `python-uv` special case in `smoke.py`.

   They are recorded in `stack-packs/README.md` and as one added line under ADR 0009's Decision.
2. **`PINNED` also accepts `[Vv]ersion=\d`.** The Spring run pins through `-d bootVersion=4.2.1`.
3. **Rails keeps `-d postgresql`** (ADR 0009, house default D3 = PostgreSQL). Its tests need a database, so two things provide one: the generated CI unit-test job gets a Postgres service when `pack.id = rails`, and the smoke test starts a throwaway Postgres container for the `rails` pack. A generic `services` field waits until a second pack needs one.
4. **No pack leaves a CI job that fails by default.** Rails typecheck is `bin/rails zeitwerk:check`; its stack conventions doc calls it a load check, not types. Spring lint is a compile with warnings as errors. Vite and Spring type-check through `build`.

## Review Focus

1. **Hyphenated repo names** (`slotwise-api`) with Django and Spring: generation succeeds and the code's module or package names are valid. Tested in Task 3 (fake `cwd: project` pack with a hyphenated name) and Task 6 (smoke profiles use hyphenated names).
2. **Re-run on an existing app**: a folder with `manage.py`, `Gemfile` or `pom.xml` gets status `app-exists`, and nothing is written. Tested in Task 3.
3. **Java or Ruby missing, or below the floor.** `java -version` prints to stderr, so the floor check must read it. The result is `toolchain-missing` with the version found. Tested in Task 3.
4. **start.spring.io rejects the pinned `bootVersion`** (once 4.2.1 leaves Initializr): `curl -f` fails, `run` exits 1, the repo is untouched, and the message names the failing command. Tested in Task 3 with a fake failing run.
5. **Rails tests with no database reachable**: the generated `docs/stack-conventions.md` and README say how to point `DATABASE_URL` at a database. Generated CI has the Postgres service. Asserted in Task 5 (CI render test) and Task 4 (conventions doc text).

---

### Task 1: Run the four generators once and record what they do

**Files:**
- Modify: `docs/research/2026-12-25-stack-packs.md`. Add a "Runs on 2026-12-25 (batch 2)" section, update "CI and Docker pins", and trim "Not verified".

Run each command in a scratch folder outside the repo, never inside it.

- [ ] **Step 1: Django.** Run `mkdir slotwise-api && cd slotwise-api && uvx --from django==6.1.4 django-admin startproject config .`, then `uv init --bare` and `uv add --no-sync django==6.1.4 gunicorn==<latest>`. Then `uv add --dev --no-sync pytest==9.2.0 pytest-django==<latest> ruff==0.17.8 mypy==2.5.0 django-stubs==<latest compatible>`.
  Record:
  - the file tree;
  - that `uv sync` then `uv run python manage.py check` pass;
  - `uv run python manage.py runserver 127.0.0.1:8000` serving `/`;
  - the versions chosen.
- [ ] **Step 2: Rails.** Establish how to run a pinned `rails new` without installing Rails into the person's gems: `gem exec -v 8.1.4.1 rails new …`, or `rails _8.1.4.1_ new` after a `gem install --install-dir <tmp>`. Run `--api -d postgresql --skip-ci --skip-docker --skip-kamal --skip-git --skip-bundle`.
  Record:
  - any other flag that writes files our layer already writes;
  - the file tree;
  - whether a test is generated;
  - that `/up` exists;
  - that `bundle lock` works without installing;
  - that `bin/rails test` passes only with a database reachable, and with which `DATABASE_URL`;
  - that `bin/rubocop` passes.
- [ ] **Step 3: Spring Boot.** Run `curl -fsSL -G https://start.spring.io/starter.zip -d type=maven-project -d bootVersion=4.2.1 -d javaVersion=<newest LTS the metadata accepts> -d dependencies=web,actuator -d groupId=com.example -d artifactId=app -d packageName=com.example.app -o starter.zip`, then `unzip -q starter.zip`.
  Record:
  - the file tree;
  - that `./mvnw -B test` passes;
  - that `./mvnw -B -q -DskipTests package` passes;
  - that `./mvnw -B -q -DskipTests compile -Dmaven.compiler.failOnWarning=true` passes;
  - that `SERVER_PORT=8081 ./mvnw spring-boot:run` answers `/actuator/health` with 200;
  - what an unknown `bootVersion` returns.
- [ ] **Step 4: React + Vite.** Run `npx --yes create-vite@9.4.2 slotwise-web --template react-ts --no-interactive --no-immediate`, then `npm pkg set packageManager=pnpm@12.30.1` and `pnpm add -D vitest@5.1.2 jsdom@<latest> @testing-library/react@<latest> --lockfile-only`.
  Record:
  - the file tree;
  - that lint and build pass;
  - that `pnpm run dev --port 5174` serves `/` with 200;
  - which test setup renders `App`.
- [ ] **Step 5: Pins.**
  - Record SHAs and versions for `ruby/setup-ruby` and `actions/setup-java` (with `distribution: temurin`), from the GitHub API.
  - Record the Docker base images: `python:3.12-slim` with the uv image already pinned, `ruby:<floor>-slim`, `eclipse-temurin:<java>-jre`, and `nginx:<stable>-alpine` for the Vite static build.
  - Build each Dockerfile draft once over the scratch project.
- [ ] **Step 6: Commit.** Commit `docs/research/2026-12-25-stack-packs.md` with the message `docs(research): record batch 2 generator runs`. If a run contradicts a value in later tasks, the recorded value wins. Note the change in the SDD ledger.

### Task 2: Loader: two toolchains, two optional fields, version pins by key

**Files:**
- Modify: `skills/bootstrap/scripts/packs.py`
- Modify: `stack-packs/README.md` (field reference)
- Modify: `docs/adr/0009-stack-pack-format-and-build-order.md` (one line under Decision, "Format" bullet: the two optional fields)
- Test: `tests/bootstrap/test_packs.py`

**Interfaces:**
- Produces:
  - `TOOLCHAINS = ("python-uv", "node-pnpm", "ruby-bundler", "java-maven")`.
  - `create.cwd`, `"parent"` (default) or `"project"`.
  - `health.port_arg`: a non-empty argv list where an element may contain `{port}` (the constant `PORT = "{port}"`).
  - `pack_values(pack)` adds `pack.java_version` (java-maven: `floor[0]`) and `pack.ruby_version` (ruby-bundler: `floor[0]`). `VALUE_NAMES` lists both.

- [ ] **Step 1: Write the failing tests** in `test_packs.py`, reusing the file's fake-pack helper. Assert:
  - `test_ruby_and_java_toolchains_are_accepted`: no problems.
  - `test_create_cwd_must_be_parent_or_project`: the value `"tmp"` gives exactly one problem naming `create.cwd`.
  - `test_port_arg_must_be_argv_with_port_placeholder`: `["--port", "{port}"]` is valid. `"--port"` (a string), and a list with no `{port}` element, each give one problem.
  - `test_run_pinned_by_version_key`: a run `[curl, -fsSL, -G, https://start.spring.io/starter.zip, -d, bootVersion=4.2.1]` has no pin problem, and the same run without the `-d bootVersion=4.2.1` pair has one.
  - `test_pack_values_java_and_ruby_versions`: `pack.java_version == "21"` for floor `["21"]`, and `pack.ruby_version == "3.4"` for floor `["3.4"]`.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests/bootstrap -p test_packs.py`. Expected: the five new tests FAIL.
- [ ] **Step 3: Implement it in `packs.py`.** `PINNED = re.compile(r"==|@\d|_\d|[Vv]ersion=\d")`. `create` accepts the optional key `cwd`, and `health` accepts the optional key `port_arg`, which is checked with `_argv` after replacing `{port}`. Add `ruby-bundler` and `java-maven` to the README field reference and to the ADR line.
- [ ] **Step 4: Run the tests.** Expected: PASS, with the batch 1 tests still passing. Then `scripts/check.sh`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): ruby and java toolchains, create.cwd and health.port_arg`.

### Task 3: Runner: run inside the project folder, new app markers, stderr version checks

**Files:**
- Modify: `skills/bootstrap/scripts/stackpack.py`
- Modify: `skills/bootstrap/references/generation.md` (the `app-exists` row lists the new marker files)
- Test: `tests/bootstrap/test_stackpack.py`

**Interfaces:**
- Consumes: the fields from Task 2.
- Produces:
  - `run_part` honours `create.cwd`. With `project`, it creates `tmp/name` before `create.run` and runs `create.run` with `cwd=tmp/name`. `after` always runs in `tmp/name`.
  - `app_file(folder)` also recognises `manage.py`, `Gemfile` and `pom.xml`.
  - `_floor_problems` reads stdout and stderr.

- [ ] **Step 1: Write the failing tests**, using the file's fake-pack and fake-command pattern (no network). Assert:
  - `test_cwd_project_runs_inside_named_folder`: a fake pack with `cwd: project`, whose run writes `marker.txt` into its cwd, and the repo name `slotwise-api`. After `run`, the repo has `marker.txt` at its root and `.buildstrata/stack.json`.
  - `test_existing_gemfile_pom_or_manage_py_is_app_exists`: each file alone makes `plan` report `app-exists`, and `run` exits 3 and writes nothing.
  - `test_java_version_on_stderr_is_read`: a fake `check` printing `openjdk version "17.0.9"` to stderr, with floor `["21"]`, gives `toolchain-missing`. The message contains `17.0.9`, and the same fake with floor `["17"]` gives `ready`.
  - `test_failed_download_leaves_repo_untouched`: a run argv that exits 22 makes `run` exit 1. The repo's file list is unchanged, and stderr names the failing command.
- [ ] **Step 2: Run** `python3 -m unittest discover -s tests/bootstrap -p test_stackpack.py`. Expected: the four new tests FAIL. The failure test may already pass; if so, keep it as a guard.
- [ ] **Step 3: Implement it in `stackpack.py`.** `check_project()` still runs after `create.run`.
- [ ] **Step 4: Run the tests.** Expected: PASS. Then `tests/run.sh`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): run generators inside the project folder; detect Rails, Spring and Django apps`.

### Task 4: The four packs and their files

**Files:**
- Create: `stack-packs/{django,rails,spring-boot,react-vite}/pack.yaml`
- Create:
  - `stack-packs/django/files/`: `Dockerfile.tmpl`, `.dockerignore.tmpl`, `.gitignore`, `config/urls.py.tmpl` (admin and `health/`), `tests/test_health.py.tmpl`, `pytest.ini`, `mypy.ini`, `docs/stack-conventions.md.tmpl`.
  - `stack-packs/rails/files/`: `Dockerfile.tmpl`, `.dockerignore.tmpl`, `test/integration/health_test.rb.tmpl` (only if Task 1 found no generated test), `docs/stack-conventions.md.tmpl`.
  - `stack-packs/spring-boot/files/`: `Dockerfile.tmpl`, `.dockerignore.tmpl`, `.gitignore`, `docs/stack-conventions.md.tmpl`.
  - `stack-packs/react-vite/files/`: `Dockerfile.tmpl`, `.dockerignore.tmpl`, `nginx.conf`, `src/App.test.tsx.tmpl`, `vitest.config.ts.tmpl`, `docs/stack-conventions.md.tmpl`.
- Modify: `stack-packs/THIRD_PARTY_NOTICES.md`, for any file adapted from a generator template, with that project's licence.
- Modify: `stack-packs/README.md` (pack list)
- Modify: `stack-packs/fastapi/pack.yaml` (add `health.port_arg: ["--port", "{port}"]`)
- Test: `tests/bootstrap/test_packs.py`, `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: Tasks 2 and 3. The values come from Task 1's recorded runs.
- Produces:

| id | matches | toolchain | create | commands | health |
|---|---|---|---|---|---|
| `django` | `["Django"]` | python-uv, floor `["3.12"]` | `cwd: project`; run `uvx --from django==6.1.4 django-admin startproject config .`; after `uv init --bare`, `uv add --no-sync django==6.1.4 gunicorn==…`, dev deps from Task 1 | install `uv sync`, dev `uv run python manage.py runserver`, test `uv run pytest`, lint/format ruff with `--extend-exclude .claude`, typecheck `uv run mypy .`, migrate `uv run python manage.py migrate` | `/health/`, 8000, `port_arg ["127.0.0.1:{port}"]` |
| `rails` | `["Ruby on Rails"]` | ruby-bundler, floor `["3.2"]` | run from Task 1 with `--api -d postgresql --skip-ci --skip-docker --skip-kamal --skip-git --skip-bundle`; after `bundle lock` | install `bundle install`, dev `bin/rails server`, test `bin/rails test`, lint `bin/rubocop`, format `bin/rubocop -a`, typecheck `bin/rails zeitwerk:check`, migrate `bin/rails db:migrate` | `/up`, 3000, `port_arg ["-p", "{port}"]` |
| `spring-boot` | `["Spring Boot"]` | java-maven, floor `["<Task 1 LTS>"]` | `cwd: project`; run the Task 1 `curl -fsSL -G …` (artifactId `app`, package `com.example.app`); after `unzip -q starter.zip` | install `./mvnw -B -q dependency:go-offline`, dev `./mvnw spring-boot:run`, test `./mvnw -B test`, lint `./mvnw -B -q -DskipTests compile -Dmaven.compiler.failOnWarning=true`, build `./mvnw -B -q -DskipTests package` | `/actuator/health`, 8080, port via `SERVER_PORT` env (no `port_arg`) |
| `react-vite` | `["React + Vite SPA"]` | node-pnpm, floor `[22.22.3, 24.15.0]`, pnpm `12.30.1` | run `npx --yes create-vite@9.4.2 {name} --template react-ts --no-interactive --no-immediate`; after `npm pkg set packageManager=pnpm@12.30.1`, `pnpm add -D vitest@5.1.2 jsdom@… @testing-library/react@… --lockfile-only` | install `pnpm install`, dev `pnpm run dev`, build `pnpm run build`, test `pnpm exec vitest run`, lint `pnpm run lint` | `/`, 5173, `port_arg ["--port", "{port}"]` |

  Each `drop` holds `DROP_ALWAYS`, `CLAUDE.md`, `README.md`, plus generator leftovers: Spring `HELP.md` and `starter.zip`; Vite `dist/**`.

- [ ] **Step 1: Write the failing tests.**
  - `test_packs.py`: `test_batch_2_packs_load` asserts that `load_packs(Path("stack-packs"), options)` has the ids `django`, `rails`, `spring-boot`, `react-vite`, with no problems. `pack_for("Ruby on Rails", packs)["id"] == "rails"`, and the same holds for the other three option texts.
  - `test_generate.py`: `test_batch_2_pack_files_render`. For a one-repo profile per pack, with the repo named `slotwise-api` or `slotwise-web`, `generate.py` writes `Dockerfile` and `docs/stack-conventions.md` with no `{{` left. The Rails `docs/stack-conventions.md` contains `DATABASE_URL`.
- [ ] **Step 2: Run them.** Expected: FAIL (the packs are missing).
- [ ] **Step 3: Write the four packs and their files** from the table above and Task 1's runs. Each Dockerfile:
  - is multi-stage;
  - runs as a non-root user;
  - exposes `{{pack.health_port}}`;
  - has a `HEALTHCHECK` with no extra package;
  - is wrapped in `{{#if F11 = Dockerfile per app}}`, like batch 1.

  Each `stack-conventions.md` says:
  - how to start the app;
  - where the health route is;
  - what the first test checks;
  - for Rails, what typecheck means and how to set `DATABASE_URL`.
- [ ] **Step 4: Run the tests.** Expected: PASS. Then `scripts/check.sh`.
- [ ] **Step 5: Commit** with the message `feat(stack-packs): Django, Rails, Spring Boot and React + Vite packs`.

### Task 5: Templates use the new toolchains

**Files:**
- Modify: `templates/common/.github/workflows/ci.yml.tmpl`
- Modify: `templates/common/README.md.tmpl` (sandbox line: `bundle add` for ruby-bundler; nothing for java-maven)
- Modify: any other template that branches on `pack.toolchain`: `commands.sh.tmpl`, `lefthook.yml.tmpl`, `Makefile.tmpl`, `settings.json.tmpl` (check each with `grep -rn 'pack.toolchain' templates`)
- Modify: `tests/bootstrap/golden/` (regenerated)
- Test: `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: `pack.java_version`, `pack.ruby_version`, `pack.build`, `pack.id` (Task 2).
- Produces CI that:
  - sets up Ruby (`ruby/setup-ruby` at the Task 1 SHA, `ruby-version: "{{pack.ruby_version}}"`, `bundler-cache: true`) or Java (`actions/setup-java` at the Task 1 SHA, `distribution: temurin`, `java-version: "{{pack.java_version}}"`, `cache: maven`) in every job that installs;
  - runs a "Type check (the build checks the types)" job whenever `pack.typecheck` is unset and `pack.build` is set. This replaces the `pack.id = nextjs` condition;
  - gives the unit-test job a `postgres` service and `DATABASE_URL` when `pack.id = rails`.

- [ ] **Step 1: Write the failing tests** in `test_generate.py`. Rendering `ci.yml` for each batch 2 pack must give:
  - for `rails`: `ruby/setup-ruby@` and `postgres` under `services:` in the unit-tests job;
  - for `spring-boot`: `actions/setup-java@` and `java-version: "<floor>"`;
  - for `react-vite`: a type-check job running `pnpm run build`;
  - for all four: no "set this up" or "not set for this stack" text, with the default N2 from `defaults/house-defaults.yaml`. Each output parses with `yaml.safe_load`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Edit the templates.**
- [ ] **Step 4: Run the tests.** Expected: PASS. Regenerate the golden tree with `UPDATE_GOLDEN=1 python3 -m unittest discover -s tests/bootstrap -p test_generate.py`. Read the golden diff: only the Next.js type-check job's wording may change. Then run `tests/run.sh`, and `actionlint` on the four rendered `ci.yml` files if it is installed.
- [ ] **Step 5: Commit** with the message `feat(templates): CI and README for Ruby and Java stack packs`.

### Task 6: Smoke tests, workflow, docs, PR

**Files:**
- Modify: `tests/stackpacks/smoke.py`
  - the health check appends `health.port_arg` with the picked port when it differs from the default, and always passes `PORT` and `SERVER_PORT`; this removes the `python-uv` special case;
  - `--locked` stays for python-uv;
  - for `rails`, it starts `postgres:<Task 1 tag>` with `docker run --rm -d -p <free port>:5432 -e POSTGRES_PASSWORD=postgres`, sets `DATABASE_URL`, and stops the container in `finally`;
  - smoke profiles use a hyphenated repo name.
- Modify: `.github/workflows/stack-packs.yml`: matrix `[fastapi, nestjs, nextjs, django, rails, spring-boot, react-vite]`; `setup-ruby` and `setup-java` steps guarded by `if: matrix.pack == …`, at the Task 1 SHAs.
- Modify: `docs/maintainers/ci.md` (smoke needs: Ruby, Java, Docker for Rails), `docs/roadmap.md` (stack packs row: batch 2 built), `README.md` if it lists the supported stacks.

- [ ] **Step 1: Run the smoke test locally** for each new pack whose toolchain is on this machine: `uv run --no-project --with pyyaml python3 tests/stackpacks/smoke.py <id> --docker-build`. Expected: every step ok, ending with the health check returning 200 and the server stopped. For a pack whose toolchain is missing here, record that in the ledger and the PR; CI runs it.
- [ ] **Step 2: Re-run the fastapi smoke test** to show that the `port_arg` change kept batch 1 working.
- [ ] **Step 3: Run** `scripts/check.sh`, `tests/run.sh` and `claude plugin validate .`. Run the `skill-reviewer` agent on `skills/bootstrap` if `generation.md` changed.
- [ ] **Step 4: Commit** with the message `test(stack-packs): smoke tests for the batch 2 packs`.
- [ ] **Step 5: Push and open the PR** from `.github/PULL_REQUEST_TEMPLATE.md`. Title: `feat(bootstrap): stack packs batch 2 (Django, Rails, Spring Boot, React + Vite)`.
  - Mark the summary as agent-written. Set the reviewer to "Nobody yet" and leave the human-review box unticked.
  - List the four rulings above for the maintainer to confirm.
  - Link the Stack packs workflow run for the PR.
