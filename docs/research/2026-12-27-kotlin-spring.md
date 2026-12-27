# Spring Boot in Kotlin (#22): how the pack is chosen, and its build, lint and coverage tools
Date: 2026-12-27   Needs: (1) D1 "Kotlin" with D2 "Spring Boot" gives a Kotlin project, D1 "Java" a Java one, from the same D2 option; (2) the same running base as the `spring-boot` pack (endpoints, port 8000, problem+json, request id, JSON logs, rate limit, Flyway/JDBC per D3, Testcontainers, Compose, Dockerfile, coverage gate); (3) every tool pinned to today's release; (4) as little new shared machinery as possible: the generated CI, the `install` and `doctor` skills and the Makefile already know the `java-maven` toolchain.

All sources were seen on 2026-12-27.

## How a pack is chosen

Before: `packs.pack_for` took the first pack whose `matches` held the D2 text, and `load_packs` refused a second pack for the same text. D2 "Spring Boot" is offered for D1 Java or Kotlin (`option_if` in `data/questionnaire.yaml`), so a Kotlin answer got Java.

| Option | For | Against |
|---|---|---|
| A new D2 option "Spring Boot (Kotlin)" | No code change in the selection | Option text is shared data (the questionnaire, the architect's proposals, goldens); the language is already D1, so the user would answer it twice |
| One pack with `{{#if D1 = Kotlin}}` in every file | One folder | Every source file exists twice inside one template (`.java` and `.kt` trees, two pom bodies); the pack's commands (lint, typecheck, coverage prefix) differ by language and `pack.yaml` has no conditions |
| **A second pack with an optional `when`** (chosen) | The packs stay plain; the rule is one condition in the grammar the questionnaire already uses (`skills/bootstrap/scripts/conditions.py`) | A small change to `packs.py` and its callers |

The rule (`packs.py`): `when` is optional, a `conditions.py` expression over question ids (no `pack.<name>`: no pack is chosen yet; not `always` or `never`). Each option is served by at most one pack without `when`; a pack with `when` may share options, and needs such a pack for each option it serves. `pack_for(stack, packs, answers)` returns the first pack (by id) whose `when` the answers meet, else the pack without `when`. `generate.packs_of` and the `.env.example` blocks pass the confirmed answers, so `stackpack.py`, `install`, `doctor` and `repo_tools` follow.

Templates that test `pack.id = spring-boot` also hold for `spring-boot-kotlin`, because `=` in `conditions.py` matches the start of a value. That is what both packs want (`data/env-vars.yaml`'s `SPRING_DATASOURCE_*` lines, `.claude/settings.json`'s protection of `pom.xml` and `mvnw`).

## Build: Maven or Gradle

| Option | Facts that matter (with source) |
|---|---|
| **Maven with `kotlin-maven-plugin`** (chosen) | start.spring.io writes it for `type=maven-project&language=kotlin` (fetched for Boot 4.2.1: `kotlin-maven-plugin` with `-Xjsr305=strict`, the `spring` compiler plugin through `kotlin-maven-allopen`, `src/main/kotlin`, `jackson-module-kotlin`, `kotlin-test-junit5`). Spring Boot's parent manages the plugin and its compile and test-compile executions ([spring-boot-starter-parent 4.2.1 pom](https://repo1.maven.org/maven2/org/springframework/boot/spring-boot-starter-parent/4.2.1/spring-boot-starter-parent-4.2.1.pom)). Keeps the `java-maven` toolchain, so CI setup, `mvnw` protection, `.tool-versions`, `install` and `doctor` need no change |
| Gradle Kotlin DSL | Kotlin's own default and start.spring.io's default for Kotlin. Needs a new toolchain (`java-gradle`) in `packs.py`, the CI templates, the Makefile, `repo_tools.yaml`, the install and doctor skills, and a new coverage task wiring. Worth it if teams ask; not needed for #22 |

The JPA compiler plugin (`jpa`, through `kotlin-maven-noarg`) is on too, as start.spring.io adds it with JPA: it gives `@Entity` classes the no-argument constructor JPA needs, and costs nothing without entities.

## Kotlin version

| Source | Version |
|---|---|
| [kotlin-maven-plugin on Maven Central](https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-maven-plugin/maven-metadata.xml) | 2.5.0 is the newest release that is not a Beta or RC (pom `Last-Modified` 2026-12-02); 2.5.20-Beta1 is newer |
| [spring-boot-dependencies 4.2.1](https://repo1.maven.org/maven2/org/springframework/boot/spring-boot-dependencies/4.2.1/spring-boot-dependencies-4.2.1.pom) | manages `kotlin.version` 2.4.21; start.spring.io writes the same |

Pinned: 2.5.0, through the `kotlin.version` property Boot's parent reads (compiler, stdlib, reflect and the compiler plugins move together). If a Spring module rejects it, 2.4.21 is the fallback Boot tested.

## Lint and format: ktlint or detekt

| Option | Facts that matter (with source) |
|---|---|
| **ktlint 1.8.0 through Spotless 3.12.0** (chosen) | ktlint is a linter with a built-in formatter; its default style is `ktlint_official` ([ktlint](https://pinterest.github.io/ktlint/latest/)). [ktlint-cli on Maven Central](https://repo1.maven.org/maven2/com/pinterest/ktlint/ktlint-cli/maven-metadata.xml): 1.8.0 is the newest (2025-11-14). The Spotless Maven plugin runs it with a pinned version and an `editorConfigOverride` ([Spotless plugin-maven README, Kotlin](https://github.com/diffplug/spotless/tree/main/plugin-maven#kotlin)); Spotless presets `intellij_idea`, so the pack sets `ktlint_official` back. The `spring-boot` pack already uses Spotless 3.12.0 ([Maven Central](https://repo1.maven.org/maven2/com/diffplug/spotless/spotless-maven-plugin/maven-metadata.xml)), so `lint` is `spotless:check` and `format` is `spotless:apply` |
| detekt | Static analysis, not a formatter. Newest stable [detekt-cli 1.23.8](https://repo1.maven.org/maven2/io/gitlab/arturbosch/detekt/detekt-cli/maven-metadata.xml) is from 2025-02-21 and built for Kotlin 2.0; [detekt 2.0](https://repo1.maven.org/maven2/dev/detekt/detekt-cli/maven-metadata.xml) is at 2.0.0-alpha.8. Its Maven plugin is a third-party one ([com.github.ozsie:detekt-maven-plugin 1.23.8](https://repo1.maven.org/maven2/com/github/ozsie/detekt-maven-plugin/maven-metadata.xml)). Revisit when detekt 2.0 is stable |
| ktlint-maven-plugin (gantsign) 3.7.1 | Runs ktlint too, but a second formatter plugin next to Spotless for no gain |

Type check: the Kotlin compiler with `-Werror` on main and test code, in a `warnings-as-errors` Maven profile so that day-to-day compiles do not fail on a warning.

## Coverage: JaCoCo or Kover

| Option | Facts that matter (with source) |
|---|---|
| **JaCoCo 0.8.16** (chosen) | Measures bytecode, so Kotlin too (its [change history](https://www.jacoco.org/jacoco/trunk/doc/changes.html) lists filters for code the Kotlin compiler generates). Same plugin, report path and `jacoco` format as the `spring-boot` pack ([Maven Central](https://repo1.maven.org/maven2/org/jacoco/jacoco-maven-plugin/maven-metadata.xml)); `check_coverage.py` already reads it, with `prefix: src/main/kotlin/` |
| Kover | JetBrains' tool; Gradle first. [kover-maven-plugin 0.9.11](https://repo1.maven.org/maven2/org/jetbrains/kotlinx/kover-maven-plugin/maven-metadata.xml) exists (2026-09-29). It would be a second coverage tool to wire into `check_coverage.py` for no gain in what the gate measures |

## Not changed

JDK 25 (eclipse-temurin, same digests as the `spring-boot` pack), Spring Boot 4.2.1, springdoc 3.3.1, Sentry 8.69.1 (9.0.0 is in alpha), the Postgres and MySQL images of Testcontainers, the dev loop (`scripts/dev.sh` and DevTools). The OpenAPI title uses the project's slug, not its name: in a Kotlin string a `$` in free text would start a template.
