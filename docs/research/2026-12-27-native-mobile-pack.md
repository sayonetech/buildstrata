# Two more packs: native mobile (E2 "Native (Swift + Kotlin)") and the Shopify app (A12, P10)

Date: 2026-12-27   Needs: (1) a pack for E2 "Native (Swift + Kotlin)" with an `ios/` SwiftUI app and an `android/` Jetpack Compose app, each calling the backend's `/api/v1` at a configured base URL (`http://10.0.2.2:8000` on the Android emulator, `http://localhost:8000` on the iOS simulator), each with a unit test, lint and format; (2) a pack for A12 "Shopify app" built on P10's default "Shopify CLI app template (React Router)", with P12's required setup (webhooks, the compliance handlers) tested; (3) both meet the bar of `stack-packs/README.md`: every version pinned, run with no prompt and no TTY, and `tests/stackpacks/smoke.py <pack>` passing.

How this was checked: Google Maven, Maven Central and the Gradle plugin portal metadata, `services.gradle.org/versions/current`, GitHub releases, npm registry metadata (`npm view <pkg> version time license`), the Shopify CLI itself, and real runs on macOS 26 (arm64) with JDK 21, the Android SDK, Swift 6.3.1 from the Command Line Tools (no Xcode), Node 24.15.0 and pnpm 12.30.1. All seen 2026-12-27.

## Native mobile: how the apps are created

There is no official generator for either app that runs without a prompt and pins a version:

- Android Studio's "New Project" wizard is a GUI; Google publishes no CLI for it.
- Xcode's project templates exist only inside Xcode (macOS), and an `.xcodeproj` is a generated file nobody reviews.

So the pack is a **template pack** (`create.kind: template`), written for Buildstrata, with three choices that keep it reviewable and pinned:

| Choice | Why |
|---|---|
| Android: Gradle Kotlin DSL with a version catalog (`gradle/libs.versions.toml`) | The layout Android Studio writes today; every version sits in one file |
| Android: the wrapper scripts (`gradlew`, `gradlew.bat`) copied from Gradle's tag v9.9.4; the wrapper **jar** is not committed. `scripts/native.sh install` downloads it from that tag and checks its SHA-256 against Gradle's published wrapper checksum | No binary in the pack; the same jar Gradle publishes |
| `gradle-wrapper.properties` carries `distributionSha256Sum` | Gradle checks the distribution it downloads |
| iOS: [XcodeGen](https://github.com/yonaskolb/XcodeGen) `project.yml`; `App.xcodeproj` and `Info.plist` are generated and ignored by git | A readable project file, no merge conflicts in `project.pbxproj` |
| iOS: the API client and its logic live in a local Swift package `ios/AppCore`, tested with Swift Testing | `swift build` and `swift test` run without Xcode (macOS Command Line Tools, Linux), so the logic is tested even where the app cannot be built |
| iOS: `swift format` (bundled with Swift 6) for lint and format | No extra tool to pin; SwiftLint 0.65.1 and the separate swift-format 604.0.0 were the alternatives |
| Android: ktlint (through the `org.jlleitschuh.gradle.ktlint` plugin, `android_studio` style) and Android Lint | ktlint is the Kotlin formatter Android Studio's style follows; Android Lint ships with AGP |
| One script, `scripts/native.sh`, behind every pack command | Runs the Android part, then the iOS part, each only when its folder is there (E3 may drop one platform) |

The base URL: Android reads `API_URL` from the Gradle property `apiUrl`, then the environment, else `http://10.0.2.2:8000` (the emulator's alias for the host), into `BuildConfig.API_URL`; cleartext HTTP is allowed in the debug manifest only. iOS reads `API_URL` from `Info.plist`, set from the build setting `API_URL` (`http://localhost:8000` by default); App Transport Security allows local networking only.

### Pins (2026-12-27)

| What | Version | Source |
|---|---|---|
| Gradle | 9.9.4; distribution SHA-256 `b2e9488498a2495d12f499d55c9a16fc48b1961ef051d384e13276e333de9f9b`, wrapper jar SHA-256 `621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8` | services.gradle.org/versions/current |
| Android Gradle Plugin | 9.5.3 (built-in Kotlin, so no `kotlin-android` plugin) | Google Maven |
| compileSdk / targetSdk / minSdk | 37.2 (`release(37) { minorApiLevel = 2 }`; Compose 1.13 needs 37.1 or later) / 37 / 26 | Android SDK repository2-3.xml |
| Kotlin (Compose compiler plugin) | 2.5.0 | Maven Central |
| Compose BOM | 2026.12.00 | Google Maven |
| androidx.activity:activity-compose | 1.13.1 | Google Maven |
| androidx.core:core-ktx | 1.20.0 | Google Maven |
| kotlinx-coroutines | 1.11.0 | Maven Central |
| kotlinx-serialization-json | 1.13.0 | Maven Central |
| JUnit | 4.13.2 | Maven Central |
| ktlint-gradle plugin / ktlint | 15.0.1 / 1.8.0 | plugins.gradle.org / Maven Central |
| XcodeGen | 2.49.1 (release zip SHA-256 `85a9fc411a8d0c1679093b9cd56f6cc4d6b360758eb8a0819cc730e10730f63b`; also in Homebrew and the mise registry) | GitHub releases |
| Swift tools version | 6.0 (iOS 17, macOS 14) | swift.org |
| JDK floor | 17 (AGP 9 and Gradle 9 need it) | developer.android.com |

Coverage (H1c, #54): one report per repo, so the gate reads the Android app's JaCoCo report (AGP's `createDebugUnitTestCoverageReport`, `enableUnitTestCoverage` on the debug build); `scripts/native.sh coverage` runs the Swift tests in the same step, but their coverage is not measured. The activity and the Compose screen are excluded as UI. An iOS-only repo (E3) has no report for the gate.

### What was run

- Android: `./gradlew testDebugUnitTest ktlintCheck lintDebug assembleDebug assembleRelease`: BUILD SUCCESSFUL; with the transport test against the JDK's HttpServer, 12 tests pass and line coverage of the measured files is 100%.
- iOS: `swift build` and `swift test` in `ios/AppCore` (8 tests passed) and `swift format lint --strict`; `xcodegen generate` wrote `App.xcodeproj`. With only the Command Line Tools, Swift Testing needs `-F` and an rpath to their `Library/Developer/Frameworks`; `scripts/native.sh` adds them only in that case.
- `xcodebuild` was **not** run: Xcode is not installed on the machine. The SwiftUI app target is unbuilt; the generated CI runs on Linux, where it cannot be built either.

## Shopify app (A12, P10 "Shopify CLI app template (React Router)")

### How the app is created

`npm init @shopify/app@5.2.9` (`@shopify/create-app`) is the official route. With `--no-input` it still needs `--organization-id` or `--client-id`, that is a Partner account login, so it cannot run in a fresh, unattended setup. The pack instead fetches the template the CLI itself uses, [Shopify/shopify-app-template-react-router](https://github.com/Shopify/shopify-app-template-react-router), at a fixed commit (`df65c99bdf385f3e091da6a01bc5b2c79997ff4e`, 2026-12-18; the repository has no releases or tags), with [giget](https://github.com/unjs/giget) 3.3.2 (MIT) from the codeload tarball URL. The template is MIT (`Copyright 2025-present, Shopify Inc.`); the generated app keeps its `LICENSE.md`, and the pack's adapted files are credited in `stack-packs/THIRD_PARTY_NOTICES.md`. Linking the app to a Partner account (`shopify app config link`) stays a step for the person.

After the fetch the pack removes the template's npm `workspaces` (pnpm reads `pnpm-workspace.yaml`), sets `packageManager`, formats `app/` with Prettier, and adds Vitest, the Shopify CLI and Prettier as exact dev dependencies. The template's own dependencies keep their caret ranges; `pnpm-lock.yaml` pins what they resolve to (for example `react-router` 7.18.2, `prisma` 6.19.3, `@shopify/shopify-app-react-router` 4.0.8).

Coverage: Vitest with V8, lcov; `all` is `app/`, less the template's admin pages, login and landing page (UI shown inside Shopify's admin) and `db.server.ts`; `logic` is the webhooks and health routes. The smoke run measured 97.9% (all) and 97.5% (logic).

The pack adds `/healthz` and `/readyz`, the three compliance webhooks (`customers/data_request`, `customers/redact`, `shop/redact`; subscribed in `shopify.app.toml` when P12 includes them), and Vitest tests that sign real webhook bodies with HMAC-SHA256: a forged signature gets 401, a signed one 200, and `shop/redact` deletes the shop's sessions.

| What | Version | Source |
|---|---|---|
| Template commit | `df65c99bdf385f3e091da6a01bc5b2c79997ff4e` (2026-12-18) | GitHub |
| giget | 3.3.2, MIT | npm |
| @shopify/cli (dev dependency) / @shopify/create-app | 5.2.9 / 5.2.9 | npm |
| vitest, @vitest/coverage-v8 | 5.1.2 | npm |
| prettier | 3.10.3 | npm |
| Admin API version in `shopify.app.toml` | 2026-10 | shopify.dev |
| Node floor | 22.22.3 or 24.15.0 (the template's `engines`) | npm, template `package.json` |
| pnpm | 12.30.1 (as the other Node packs) | npm |

pnpm 12's supply-chain settings: `blockExoticSubdeps: true` is set. `minimumReleaseAge` (seven days) and `trustPolicy: no-downgrade` were tried and rejected: 21 lockfile entries the template resolves today were published in the last seven days, and `chokidar` 4.0.3 fails the trust check. Semgrep's pnpm rules ask for those settings only when `pnpm-workspace.yaml` declares `packages`, so the pack declares none; the first extension needs it, and the stack conventions say so.

### How the pack is selected

A12 "Shopify app" with P10 "Shopify CLI app template (React Router)" means the web part is the Shopify app, whatever C2 says (P10's options are only asked under A12). The smallest change: the pack's `matches` lists every C2 option and carries `when: "A12 = Shopify app and P10 = Shopify CLI"`; `pack_for` picks a pack with a matching `when` before the pack without `when` for the same option. No questionnaire or generator change is needed.

Limits: it needs C1 = Yes (a web part). A "standalone web app and a Shopify app" project gets only the Shopify app as its web part. A later change could let `packs_of` add a Shopify part from A12 and P10 directly.

## Sources

- Gradle releases and checksums: <https://services.gradle.org/versions/current>, <https://gradle.org/release-checksums/>, seen 2026-12-27.
- Android Gradle Plugin and AndroidX: <https://maven.google.com/web/index.html>, <https://developer.android.com/build/releases/gradle-plugin>, seen 2026-12-27.
- Kotlin, coroutines, serialization, JUnit, ktlint: <https://central.sonatype.com/>, seen 2026-12-27.
- ktlint-gradle: <https://plugins.gradle.org/plugin/org.jlleitschuh.gradle.ktlint>, seen 2026-12-27.
- XcodeGen: <https://github.com/yonaskolb/XcodeGen/releases>, seen 2026-12-27.
- Swift Testing and swift-format in the toolchain: <https://www.swift.org/>, seen 2026-12-27.
- Shopify app template: <https://github.com/Shopify/shopify-app-template-react-router>, seen 2026-12-27.
- Shopify CLI `app init` flags: `npx @shopify/create-app@5.2.9 --help`, run 2026-12-27.
- Compliance webhooks: <https://shopify.dev/docs/apps/build/compliance/privacy-law-compliance>, seen 2026-12-27.
- pnpm settings: <https://pnpm.io/settings>, seen 2026-12-27.
