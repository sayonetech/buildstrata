# Trial decisions, slice 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the questionnaire, bootstrap, pack and install changes decided in ADRs 0036–0039, 0041 (C2 split and Nuxt SPA only), 0042 (questionnaire options and defaults only) and 0043.

**Architecture:** Questionnaire data changes (`data/questionnaire.yaml`, `defaults/house-defaults.yaml`) with the bootstrap scripts that read them (`skills/bootstrap/scripts/`), small template changes in three stack packs, and one install-set item that gains a checksummed download.

**Tech Stack:** Python 3.11 stdlib + PyYAML (scripts, `unittest` tests), YAML data, pack templates (`{{#if}}` grammar of `skills/bootstrap/scripts/conditions.py`).

**Spec:** `docs/adr/0036-django-admin-off-by-default.md`, `0037-b12-covers-mobile-languages.md`, `0038-expo-enforces-the-minimum-android-version.md`, `0039-local-only-hosting-answer.md`, `0041-vue-vite-and-nuxt-are-separate-options.md`, `0042-c4-defaults-for-angular-vue-and-svelte.md`, `0043-jdtls-without-a-second-jdk.md`; research `docs/research/2026-12-28-c4-ui-default-non-react.md`, `docs/research/2026-12-28-install-tool-conflicts.md`.

**Out of this slice:** ADR 0040; the Vue (Vite SPA) stack pack; installing the C4 libraries inside the packs.

## Global Constraints

- Option text is copied, never paraphrased; new option text is exactly as written in this plan.
- No default for any id in `no_default` (B1, C2, C5, C6, D1, D2, ...).
- A question screen shows at most 4 options; multi-select B12 is shown by the architect as three screens of at most 4.
- Every `ask_if` / `option_if` / `when` uses only `conditions.py` grammar: `QID = v`, `QID != v`, `includes`, `set`, `and`, `or`. `=` is a case-insensitive prefix match.
- Commits: Conventional Commits, `git commit -s`, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. `scripts/check.sh` passes before each commit. Never edit versions or CHANGELOG.md.
- After a template change: `UPDATE_GOLDEN=1 python3 -I -m unittest discover -s tests/bootstrap -p 'test_generate.py' -k test_golden_tree_matches -k test_stack_without_pack_unchanged`, then read the golden diff.
- Pack smoke test: `uv run --no-project --with pyyaml python3 tests/stackpacks/smoke.py <pack>` (PATH as in docs/maintainers; Rails and Rust run in CI).
- New pins: exact versions, seen on the registry on the day; the pack comment says where and when.

## Review Focus

1. A profile saved before this change with C2 = "Vue / Nuxt" must still load and generate Nuxt (Task 1 test `test_old_vue_nuxt_answer_reads_as_nuxt`).
2. F2 = "Not yet (local only)" must not leave cloud wording in generated docs: ADR 0005 hosting, docs/deploy.md, CLAUDE.md (Task 2 test `test_local_only_has_no_cloud_words`).
3. C4 with C2 unanswered still offers every option and recommends none it cannot show (Task 1 test `test_c4_recommendation_follows_c2`, pending case).
4. jdtls: a Java older than 25 on PATH must not pick the tarball path (Task 6 test `test_jdtls_needs_java_25`).
5. Expo with E9 = "Latest two major versions" keeps the TODO and adds no `minSdkVersion` (Task 4 test).

---

### Task 1: Questionnaire: C2 split, C4 per C2, B12 mobile, F2 local only

**Files:**
- Modify: `data/questionnaire.yaml` (C2 ~385, C4 ~404, B12 ~283, F2 ~1129, F4 ~1150, and `ask_if` of F1, F3, F7, F9, F14, F15, L3, N4, N5, N6, N8, K4)
- Modify: `defaults/house-defaults.yaml` (`suggestions:`)
- Modify: `skills/bootstrap/scripts/questionnaire.py` (`recommended_for`, the answer-rename map)
- Modify: `stack-packs/nuxt/pack.yaml` (`matches`), `stack-packs/shopify-app/pack.yaml` (C2 list), `defaults/plugins.yaml` (`C2 = Vue / Nuxt` → `C2 = Nuxt`; rebuild `skills/install/install-set.json` with `scripts/build_install_set.py`), `skills/architect/references/stack-pool.md` row, `skills/architect/SKILL.md` step 3 (B12 screens) and step 6 (mobile tie-break)
- Test: `tests/bootstrap/test_option_conditions.py`, `tests/bootstrap/test_questionnaire.py` (or the file that tests `recommended_for`), `tests/bootstrap/test_packs.py:493`, `tests/install/test_project_scope.py`

**Interfaces:**
- Produces: C2 options `"Vue (Vite SPA)"` and `"Nuxt"` (replacing `"Vue / Nuxt"`); F2 option `"Not yet (local only)"`; F4 option `"dev only"`; B12 options gain `"Dart"`, `"Swift"`; C4 options gain `"Angular Material"`, `"spartan/ui + Tailwind"`, `"Nuxt UI"`, `"shadcn-vue + Tailwind"`, `"shadcn-svelte + Tailwind"`, `"Skeleton"`.
- Produces: `recommended_for(q, defaults, offered=None, answers=None)`: a `suggestions` entry whose `when` holds for `answers` and names `q["id"]` with a value in `offered` wins over `q["default"]`.
- Produces: `RENAMED_OPTIONS = {"C2": {"Vue / Nuxt": "Nuxt"}}` in `questionnaire.py`, applied wherever stored answers are read (`_answers` / `confirmed_answers`).

- [ ] **Step 1: Write the failing tests**
  - `test_c2_offers_vue_vite_and_nuxt`: C2 options contain `"Vue (Vite SPA)"` and `"Nuxt"`, not `"Vue / Nuxt"`.
  - `test_old_vue_nuxt_answer_reads_as_nuxt`: a profile with `C2: {value: "Vue / Nuxt"}` reads back as `"Nuxt"`, and `test_packs` maps it to pack `nuxt`.
  - `test_c4_recommendation_follows_c2`: offered C4 for C2 = Angular is `["Angular Material", "spartan/ui + Tailwind", "Tailwind only", "Custom design system"]` and recommended is `"Angular Material"`; Nuxt → `"Nuxt UI"`; Vue (Vite SPA) → `"Nuxt UI"`; SvelteKit → `"shadcn-svelte + Tailwind"`; React → `"shadcn/ui + Tailwind"`; C2 unanswered → every option offered and recommended `"shadcn/ui + Tailwind"`.
  - `test_b12_has_dart_and_swift`: both in B12's options; `"No constraint, choose the best"` stays last.
  - `test_local_only_skips_cloud_questions`: with F2 = `"Not yet (local only)"`, `ask_if` is false for F1, F3, F7, F9, F14, F15, L3, N4, N5, N6, N8, K4, and F4 offers only `"dev only"`; with F2 = `"AWS"` each is asked as before.
- [ ] **Step 2: Run them, expect FAIL** — `python3 -I -m unittest discover -s tests/bootstrap -p 'test_option_conditions.py'` (and the others).
- [ ] **Step 3: Change the data.**
  - C2 options in alphabetical order, with `"Nuxt"` and `"Vue (Vite SPA)"` in place of `"Vue / Nuxt"`.
  - C4 `option_if`:
    - `"Angular Material"` and `"spartan/ui + Tailwind"`: `C2 = Angular`
    - `"Nuxt UI"` and `"shadcn-vue + Tailwind"`: `C2 = Nuxt or C2 = Vue`
    - `"shadcn-svelte + Tailwind"` and `"Skeleton"`: `C2 = SvelteKit`
    - the four React options keep `C2 = Next.js or C2 = React`
  - `suggestions:` gains three entries:
    - `when: "C2 = Angular"` with `C4: "Angular Material"`
    - `when: "C2 = Nuxt or C2 = Vue"` with `C4: "Nuxt UI"`
    - `when: "C2 = SvelteKit"` with `C4: "shadcn-svelte + Tailwind"`
  - B12: `"Dart"` and `"Swift"` in alphabetical place among the languages.
  - F2: `"Not yet (local only)"` last.
  - F4: `"dev only"` with `option_if: "F2 = Not yet"`. The other F4 options get `option_if: "F2 != Not yet"`.
  - Each listed question's `ask_if` is ANDed with `F2 != Not yet`. `always` becomes `F2 != Not yet`. N6's `D3 set` becomes `D3 set and F2 != Not yet`. F15's `F2 set` becomes `F2 set and F2 != Not yet`.
- [ ] **Step 4: Implement** `recommended_for(..., answers=None)` and `RENAMED_OPTIONS`; pass `answers` from `build_question`. Update the references listed under Files.
- [ ] **Step 5: Run the bootstrap and install tests, expect PASS.** Run `scripts/check.sh` and the golden update, then read the golden diff (C2 wording only).
- [ ] **Step 6: Commit** `feat(questionnaire): Vue (Vite SPA) and Nuxt, C4 per web framework, B12 mobile, local-only hosting (ADRs 0037, 0039, 0041, 0042)`

### Task 2: Bootstrap: generated docs for a local-only project

**Files:**
- Modify: `skills/bootstrap/scripts/deploy.py` (the `pack.deploy_todo` text when F2 = Not yet)
- Modify: `templates/adr/0005-hosting.md.tmpl`, the CLAUDE.md template's hosting line (find it with `git grep -n "F2" templates/common`), `templates/common/docs/deploy.md.tmpl`
- Modify: `skills/architect/SKILL.md` and `skills/bootstrap/references/generation.md` (a local-only project gets no `kind: infra` repo)
- Test: `tests/bootstrap/test_generate.py`

**Interfaces:**
- Consumes: Task 1's F2 option `"Not yet (local only)"`.
- Produces: `pack.deploy_todo` = "Not hosted yet (F2 = Not yet (local only)): no deploy workflow. Re-run `buildstrata:bootstrap` with a cloud to add it." (exact text).

- [ ] **Step 1: Write the failing test** `test_local_only_has_no_cloud_words`: the fixture profile with F2 = `"Not yet (local only)"` and F1, F3, F7, F9, F14, F15, L3, N4, N5, N6, N8 and K4 removed generates no `.github/workflows/deploy*.yml`, `rollback.yml` or `infra.yml`. Its ADR 0005, `CLAUDE.md` and `docs/deploy.md` contain `"Not hosted yet"` and none of `"AWS"`, `"EC2"`, `"CloudWatch"`, `"Terraform"`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `deploy.py` sets the text above. The templates branch on `{{#if F2 = Not yet}}`. The architect skill gets one rule: F2 = Not yet → no infra repo.
- [ ] **Step 4: Run the bootstrap tests and the golden update, expect PASS** (the goldens don't change: the fixture is AWS).
- [ ] **Step 5: Commit** `feat(bootstrap): a local-only project gets no cloud docs or deploy workflows (ADR 0039)`

### Task 3: Django: admin off unless asked

**Files:**
- Modify: `data/questionnaire.yaml`: new question `D18`. Text: `"Django admin site"`. Single. Options `["No", "Yes"]`. Default `"No"`. `ask_if: "D2 = Django"`. `prefill: "Yes"` (from requirements that list admin or back-office screens). `drives: "/admin/ route and the create_dev_admin command"`.
- Modify: `stack-packs/django/files/config/urls.py.tmpl`, `config/settings/base.py.tmpl`, `docs/stack-conventions.md.tmpl`, `stack-packs/django/pack.yaml` (the `admin:` README block and the files `apps/accounts/admin.py` and `management/commands/create_dev_admin.py` + its test only when `D18 = Yes`, using the pack's existing conditional-file mechanism; read `pack.yaml` for `files_if` or the equivalent and follow it)
- Test: `tests/bootstrap/test_packs.py` (or the Django pack test), smoke `django`

**Interfaces:**
- Produces: `D18` answer, `"Yes"` / `"No"`.

- [ ] **Step 1: Write the failing test** `test_django_admin_follows_d18`: render the Django pack with D18 = No. `urls.py` has no `admin`, `base.py` has no `"django.contrib.admin"`, there is no `create_dev_admin.py`, and the README has no `/admin/`. With D18 = Yes, all of them are present.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** with `{{#if D18 = Yes}}` blocks and the pack's conditional files.
- [ ] **Step 4:** Run the tests and `smoke.py django` (with D18 unset it means No; the smoke must pass), then update the goldens.
- [ ] **Step 5: Commit** `feat(django): the admin site only when D18 = Yes (ADR 0036)`

### Task 4: Expo: Android minimum from E9

**Files:**
- Modify: `stack-packs/expo/pack.yaml` (`create.extras` for `E9 = iOS 15` and `E9 = iOS 16`: `pnpm add --save-exact expo-build-properties@<pin> --lockfile-only`; the pin is the version matching the pack's Expo SDK, from `npx expo install --check` or the npm registry, seen today), `stack-packs/expo/files/app.config.ts` → `app.config.ts.tmpl` (plugin `["expo-build-properties", {android: {minSdkVersion: 26 | 29}}]`), `files/docs/stack-conventions.md.tmpl` (drop the Android TODO for those two answers; keep it for "Latest two major versions" / Other), the pack header comment
- Test: the Expo pack render test in `tests/bootstrap/test_packs.py`; smoke `expo`

- [ ] **Step 1: Write the failing test** `test_expo_min_sdk_follows_e9`:
  - E9 = `"iOS 15 / Android 8 (API 26)"`: the config has `minSdkVersion: 26`, and `expo-build-properties` is in the extras run.
  - API 29: the config has `29`.
  - `"Latest two major versions"`: no `expo-build-properties`, no `minSdkVersion`, and the TODO is still there.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** Run the tests and `smoke.py expo`. Expo's `prebuild` or its config check must accept the plugin. Then update the goldens.
- [ ] **Step 5: Commit** `feat(expo): set Android minSdkVersion from E9 with expo-build-properties (ADR 0038)`

### Task 5: Nuxt: C6 = SPA turns server rendering off

**Files:**
- Modify: `stack-packs/nuxt/files/nuxt.config.ts.tmpl` (`ssr: false` inside `{{#if C6 = SPA}}`), `files/docs/stack-conventions.md.tmpl` (one sentence), `files/Dockerfile.tmpl` only if SPA output needs a different serve step (check `nuxt generate` vs `nuxt build` with `ssr: false`; Nuxt docs via Context7)
- Test: Nuxt pack render test; smoke `nuxt`

- [ ] **Step 1: Write the failing test** `test_nuxt_spa_follows_c6`: with C6 = SPA, `nuxt.config.ts` contains `ssr: false`. With SSR or unanswered, it doesn't.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** Run the tests and `smoke.py nuxt`, once with the default answers and once with C6 = SPA if the smoke accepts answers (otherwise the render test is the check). Then update the goldens.
- [ ] **Step 5: Commit** `feat(nuxt): C6 = SPA turns server rendering off (ADR 0041)`

### Task 6: Install jdtls without a second JDK

**Files:**
- Create: `skills/install/scripts/jdtls.py`: `main(argv) -> int`, stdlib only. Arguments: `--version 1.64.0 --stamp 202612071418 --sha256 <hex>`.
  1. Find `java` on PATH and read its major version from `java -version` (stderr).
  2. If it is below 25, exit 3 so the caller falls back to brew.
  3. Download `https://download.eclipse.org/jdtls/milestones/{version}/jdt-language-server-{version}-{stamp}.tar.gz` to a temp file.
  4. Check its sha256. On a mismatch, exit 1 without extracting.
  5. Extract to `~/.local/share/buildstrata/jdtls/{version}` and link `bin/jdtls` to `~/.local/bin/jdtls`.
  6. Print the installed version.
- Modify: `defaults/plugins.yaml` id 98 `cli`. `version: "1.64.0"`. `macos`: `python3 -I <plugin dir>/skills/install/scripts/jdtls.py ... || { [ $? -eq 3 ] && brew install jdtls; }`, written so a brew run is reported as adding a JDK. `linux`: the same command without the brew fallback. `check`: `jdtls --version` or the link target. The sha256 comes from the published `.tar.gz.sha256` file, fetched today. Mark the pin as hand-held in `scripts/pin-cli-versions.py` (as `typescript` is), since no registry knows it. Rebuild `install-set.json`.
- Test: `tests/install/test_jdtls.py`

**Interfaces:**
- Produces: exit codes 0 installed, 1 download or checksum failed, 3 no Java 25+ (use brew).

- [ ] **Step 1: Write the failing tests:**
  - `test_jdtls_needs_java_25`: a stub `java` printing `openjdk version "21.0.5"` gives exit 3 and downloads nothing.
  - `test_checksum_mismatch_installs_nothing`: a local tarball served through a patched `urlopen`, with the wrong sha256, gives exit 1 and leaves no `~/.local/bin/jdtls` under a temp HOME.
  - `test_installs_and_links`: the right sha256 gives exit 0 and a link to `.../jdtls/1.64.0/bin/jdtls`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** `jdtls.py` and the plugins.yaml entry.
- [ ] **Step 4:** Run `python3 -I -m unittest discover -s tests/install`, `scripts/check.sh`, and one real run on this Mac. mise has Temurin 25. This run downloads 50 MB into `~/.local/share/buildstrata`; remove it afterwards and say so.
- [ ] **Step 5: Commit** `feat(install): jdtls from Eclipse's pinned download when Java 25+ is present (ADR 0043)`
