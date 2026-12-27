# 0028: A stack pack may be picked by the answers (`when`), and Spring Boot in Kotlin is its first user

- Status: Proposed
- Date: 2026-12-27
- Issue: #22
- Research: [docs/research/2026-12-27-kotlin-spring.md](../research/2026-12-27-kotlin-spring.md)
- Builds on: [0009](0009-stack-pack-format-and-build-order.md) (the stack pack format)

## Context

A stack pack serves the D2 (backend) or web option texts listed in its `matches`, and `load_packs` refused a second pack for the same text. Some options need different packs by another answer: D2 "Spring Boot" is offered for D1 Java and D1 Kotlin, and a Kotlin answer got the Java pack. A Shopify app (A12) built with the Shopify CLI (P10) needs a pack of its own while it shares option text with the plain web packs.

## Decision

1. `pack.yaml` gains an optional `when`: a `conditions.py` expression over question ids (the grammar the questionnaire already uses; no `pack.<name>`, since no pack is chosen yet; not `always` or `never`).
2. Each option is served by at most one pack without `when`. A pack with `when` may share options with one; loading refuses a pack with `when` that shares none, so a `when` pack always sits beside a plain one.
3. `packs.pack_for(stack, packs, answers)` returns the first pack, by id, whose `when` the confirmed answers meet; else the pack without `when`. The generator, the `.env.example` blocks, `stackpack.py`, `install`, `doctor` and `repo_tools` all pass the answers.
4. `spring-boot-kotlin` (`when: "D1 = Kotlin"`) keeps the `java-maven` toolchain: Maven with `kotlin-maven-plugin` (Kotlin 2.5.0), ktlint 1.8.0 through Spotless 3.12.0, the compiler with `-Werror` as the type check, and JaCoCo 0.8.16 for coverage. Everything else is the `spring-boot` pack's.
5. Templates that test `pack.id = spring-boot` also hold for `spring-boot-kotlin`, because `=` matches the start of a value. Both packs want that.

## Options considered

- A new D2 option "Spring Boot (Kotlin)": the language is already D1, so the user would answer it twice, and option text is shared data.
- One pack with `{{#if D1 = Kotlin}}` in every file: every source file would exist twice in one template, and `pack.yaml` commands have no conditions.
- Gradle Kotlin DSL (Kotlin's and start.spring.io's default): needs a new toolchain across CI, the Makefile, `repo_tools.yaml`, install and doctor. Revisit if teams ask.
- detekt for lint: not a formatter, and its Kotlin 2 release is still in alpha. Kover for coverage: a second coverage tool for no gain.

## Consequences

- A new pack variant is one folder with a `when`, with no change to the questionnaire.
- The order among `when` packs is their id order. Two packs whose `when` both hold for one answer set would be ambiguous; none do today.
- Prefix matching on `pack.id` means a new pack whose id starts with another's inherits its conditions; name packs with that in mind.
