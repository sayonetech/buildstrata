# How should the generated CI enforce the coverage target, for each stack pack?

Date: 2026-12-26   Needs: issue #54. CI measures coverage and fails below the target the profile sets (H1 for a backend, H1b for web, H1c for mobile); the scope follows the answer ("business logic", "hooks, utils and state logic"); a freshly generated repo passes; nothing is called a coverage gate until it is one; packs may not overwrite a generator's own files (`pom.xml`, `test/test_helper.rb`), and pack commands are argv lists rendered with `shlex.join`.

## Options

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| A. Each tool's own threshold (`--cov-fail-under`, Vitest `thresholds`, SimpleCov `minimum_coverage`, JaCoCo `check` rules, `cargo llvm-cov --fail-under-lines`, a Go shell check) | Scope and empty-scope behaviour differ per tool (below). JaCoCo's `check` needs `<rules>` in `pom.xml` and SimpleCov's minimum needs code at the top of `test_helper.rb`: both are generator files a pack must not overwrite. Go has no fail-under at all | per tool | yes |
| B. Each tool writes a standard report; one small checker generated into the repo applies the target and scope | The same glob scope, empty-scope rule and message for every stack. The checker is stdlib Python, testable offline with sample reports; repos already need `python3` for their hooks. Only the run commands need a real run | ours (Apache-2.0) | ours |

## Findings: the tool per stack

| Stack | Tool @ version | Licence | Report | Run (no generator file changed) | Seen |
|---|---|---|---|---|---|
| FastAPI, Django | pytest-cov 7.1.0 on coverage.py 7.18.0 (needs Python ≥3.11) | MIT; Apache-2.0 | Cobertura XML | `uv run pytest --cov=. --cov-report=xml:coverage.xml` | [pytest-cov](https://pypi.org/pypi/pytest-cov/json), [coverage](https://pypi.org/pypi/coverage/json), 2026-12-26 |
| NestJS, Next.js, React + Vite | @vitest/coverage-v8 5.1.2 (peer `vitest: 5.1.2`, exact) | MIT | lcov | `vitest run --coverage.enabled --coverage.reporter=lcov --coverage.include=<glob>` | [npm](https://registry.npmjs.org/@vitest%2Fcoverage-v8), [Vitest coverage config](https://vitest.dev/config/coverage), 2026-12-26 |
| Rails | SimpleCov 1.3.3 (1.4.0 needs Ruby ≥3.4; the pack floor is 3.3) | MIT | `coverage/.resultset.json` | `bundle exec ruby -rsimplecov bin/rails test` with `COVERAGE=1`, a pack-owned `.simplecov` that starts only when `COVERAGE` is set, `PARALLEL_WORKERS=1` | [RubyGems versions](https://rubygems.org/api/v1/versions/simplecov.json), [README v1.4.0](https://github.com/simplecov-ruby/simplecov/blob/v1.4.0/README.md), 2026-12-26 |
| Spring Boot | jacoco-maven-plugin 0.8.16 (Java 25 support since 0.8.14) | EPL-2.0 | JaCoCo XML | `./mvnw -B org.jacoco:jacoco-maven-plugin:0.8.16:prepare-agent test org.jacoco:jacoco-maven-plugin:0.8.16:report` | [Maven Central](https://repo1.maven.org/maven2/org/jacoco/jacoco-maven-plugin/maven-metadata.xml), [changes](https://www.jacoco.org/jacoco/trunk/doc/changes.html), 2026-12-26 |
| Go | the toolchain (`go test -coverprofile`), no fail-under flag in Go 1.27 | BSD-3-Clause | cover profile | `go test -coverpkg=./... -coverprofile=coverage.out ./...` | [go.dev/dl](https://go.dev/dl/?mode=json), `go help testflag`, 2026-12-26 |
| Rust | cargo-llvm-cov 0.9.4, installed in CI by taiki-e/install-action v2.91.10 (commit `fa9a249`), plus rustup's `llvm-tools-preview` | Apache-2.0 OR MIT | lcov | `cargo llvm-cov --locked --lcov --output-path lcov.info` | [crates.io](https://crates.io/crates/cargo-llvm-cov), [README v0.9.4](https://github.com/taiki-e/cargo-llvm-cov/blob/v0.9.4/README.md), [install-action tag](https://github.com/taiki-e/install-action/releases/tag/v2.91.10), 2026-12-26 |

- Every version and licence above was read twice on 2026-12-26: by the research agent from the registry pages and release sources, and again by the maintainer's session from the PyPI, npm, RubyGems, Maven Central and crates.io APIs and the GitHub tag API (the install-action tag points at a commit, not a tag object).
- **NestJS already tests with Vitest.** `@nestjs/cli` 12.1.0 `new` defaults to ESM with Vitest, and its `ts-esm` template already lists `@vitest/coverage-v8 ^5.1.2` ([cli 12.1.0](https://registry.npmjs.org/@nestjs/cli/-/cli-12.1.0.tgz), [schematics 12.1.0](https://registry.npmjs.org/@nestjs/schematics/-/schematics-12.1.0.tgz), seen 2026-12-26; matches [2026-12-25-stack-packs.md](2026-12-25-stack-packs.md)). Next.js and React + Vite add it next to `vitest@5.1.2`.
- **Empty scope differs per tool** (read in each released source, not run): Vitest with no matching file passes (`'Unknown' < N` is false); coverage.py with no data raises `NoDataError`, which pytest-cov turns into 0% and a failure; JaCoCo with no lines passes (ratio NaN); SimpleCov with 0 relevant lines reports 100%; Go's `go tool cover -func` reports 0.0% and cargo-llvm-cov returns 0, so both fail. A fresh repo has no `services/` folder, so option A would fail some stacks on day one.
- **Vitest counts only loaded files** unless `coverage.include` is set (`coverage.all` was removed in Vitest 4, [migration guide](https://github.com/vitest-dev/vitest/blob/v4.0.0/docs/guide/migration.md)). So the run passes `--coverage.include`, a glob: pack argv may now hold `*`, `{` and `}` in `coverage.run` only, which is safe because every argv is rendered with `shlex.join`.
- **Rails runs tests in parallel workers** above a threshold, and SimpleCov loses a worker's coverage unless `test_helper.rb` merges it. `PARALLEL_WORKERS=1` keeps one process without editing that file.
- **Entry points are never run by unit tests** (`manage.py`, `wsgi.py`, `main.ts`, `main.tsx`, `*Application.main`, `main.go`, `main.rs`, Next.js layouts and pages). The research estimated Go's starter at about 40% and Spring's at about a third with them counted.

## Not verified

- No run command has been run yet: the stack-packs smoke workflow runs each one on a freshly generated repo, with the gate as CI runs it and the whole app against the highest target any answer can set. Its result on the pull request is the verification.
- SimpleCov 1.3.3 with Rails 8.1.4.1. The first smoke run showed `bundle add --group --require` writes `:group =>` hash syntax, which the Rails RuboCop style rejects, so the pack adds the gem to the default group and `.simplecov` starts it only when `COVERAGE` is set.
- Whether coverage.py with `--cov=.` lists files under `.venv/` (the checker leaves them out either way).

## Recommendation

**Option B.** It meets every need with one behaviour for all nine stacks, changes no generator file, and the part that decides pass or fail is ours and tested offline. Option A lost because Spring and Rails would need generator files changed, Go would need a shell script anyway, and the empty-scope behaviour would differ per stack.
