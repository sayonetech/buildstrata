# 0043: Install jdtls without a second JDK when Java 25 or newer is present

- Status: Accepted
- Date: 2026-12-28
- Issue: [#102](https://github.com/sayonetech/buildstrata/issues/102) (item 15), [#105](https://github.com/sayonetech/buildstrata/issues/105) (items 15–16), [#108](https://github.com/sayonetech/buildstrata/issues/108)
- Research: [docs/research/2026-12-28-install-tool-conflicts.md](../research/2026-12-28-install-tool-conflicts.md)

## Context

For Java projects the install step runs `brew install jdtls`. The Homebrew formula depends on Homebrew's own JDK (openjdk
27, about 374 MB with its dependencies), which jdtls does not use when `JAVA_HOME` points at the project's JDK. jdtls
needs Java 25 or newer, which the Java packs already install through mise. Linux had no automatic install.

## Decision

- When a Java 25 or newer runtime is already on the machine, the install step installs jdtls from Eclipse's pinned
  release download. It checks the download against its published sha256, extracts it to the user's tools folder and
  links the `jdtls` wrapper into `~/.local/bin`. The same path works on Linux.
- Otherwise it keeps `brew install jdtls`, and the report says Homebrew adds its own JDK.

The maintainer accepted the research note's recommendation on 2026-12-28. The note's code-review-graph part is moot:
ADR 0035 drops that tool.

## Consequences

- No unused JDK on machines that already have the project's Java.
- One more pinned download (version and sha256) for the pin script to refresh.
- Not verified: that Claude Code started outside a mise shell finds the Java 25 runtime. If it does not, the install
  step falls back to Homebrew's.
