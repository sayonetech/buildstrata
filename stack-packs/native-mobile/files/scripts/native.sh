#!/bin/sh
# One entry point for the two native apps: `sh scripts/native.sh <task>` runs the task for android/ (Gradle) and
# ios/ (Swift), each when its folder is there. Tasks: install, dev, build, test, coverage, lint, format, typecheck, lock.
# coverage: the tests, with the Android app's JaCoCo report (android/app/build/reports/coverage/test/debug/report.xml).
# The Makefile and CI call it; docs/stack-conventions.md says what each task runs.
set -eu

cd "$(dirname "$0")/.."
ROOT=$(pwd)
TASK=${1:-}

# gradle-wrapper.jar of Gradle 9.9.4, from the Gradle repository at that tag, checked against the wrapper checksum
# Gradle publishes (https://services.gradle.org/versions/current, wrapperChecksum).
WRAPPER_URL=https://raw.githubusercontent.com/gradle/gradle/v9.9.4/gradle/wrapper/gradle-wrapper.jar
WRAPPER_SHA256=621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8
WRAPPER_JAR=android/gradle/wrapper/gradle-wrapper.jar
SWIFT_SOURCES="App AppCore/Sources AppCore/Tests AppCore/Package.swift"

say() { printf 'native: %s\n' "$*" >&2; }
fail() {
    say "$*"
    exit 1
}

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

# API_URL from .env (only that line: the file is never run as a script), for the builds people run by hand.
load_api_url() {
    if [ -z "${API_URL:-}" ] && [ -f .env ]; then
        API_URL=$(sed -n 's/^API_URL=//p' .env | tail -n 1)
        [ -n "$API_URL" ] && export API_URL
    fi
    return 0
}

# ---- Android ---------------------------------------------------------------------------------------------

wrapper() {
    [ -f "$WRAPPER_JAR" ] && [ "$(sha256 "$WRAPPER_JAR")" = "$WRAPPER_SHA256" ] && return 0
    command -v curl >/dev/null 2>&1 || fail "curl is needed once, to fetch $WRAPPER_JAR"
    say "fetching $WRAPPER_JAR (Gradle 9.9.4) and checking its checksum"
    curl -fsSL --retry 3 -o "$WRAPPER_JAR.part" "$WRAPPER_URL"
    if [ "$(sha256 "$WRAPPER_JAR.part")" != "$WRAPPER_SHA256" ]; then
        rm -f "$WRAPPER_JAR.part"
        fail "$WRAPPER_JAR: checksum mismatch, not used"
    fi
    mv "$WRAPPER_JAR.part" "$WRAPPER_JAR"
}

android_sdk() {
    [ -n "${ANDROID_HOME:-}" ] && return 0
    grep -q '^sdk.dir=' android/local.properties 2>/dev/null && return 0
    for dir in "$HOME/Library/Android/sdk" "$HOME/Android/Sdk"; do
        if [ -d "$dir" ]; then
            export ANDROID_HOME="$dir"
            return 0
        fi
    done
    fail "no Android SDK: install Android Studio (or the command-line tools) and set ANDROID_HOME"
}

gradle() {
    wrapper
    android_sdk
    (cd android && sh ./gradlew --console=plain "$@")
}

# ---- iOS ---------------------------------------------------------------------------------------------------

has_xcode() { xcodebuild -version >/dev/null 2>&1; }

# Without Xcode there is no iOS build; the AppCore package still builds and tests with any Swift 6 toolchain.
swift_ok() {
    command -v swift >/dev/null 2>&1 && return 0
    [ "${CI:-}" = "true" ] && fail "Swift is not installed"
    say "skipping ios/: Swift is not installed (Xcode on macOS, or https://www.swift.org/install/)"
    return 1
}

# The Command Line Tools ship Swift Testing outside the default search paths; Xcode and Linux toolchains do not need this.
swift_test_flags() {
    dev=$(xcode-select -p 2>/dev/null || true)
    case "$dev" in
        */CommandLineTools)
            lib="$dev/Library/Developer"
            printf '%s\n' -Xswiftc "-F$lib/Frameworks" -Xlinker "-F$lib/Frameworks" \
                -Xlinker -rpath -Xlinker "$lib/Frameworks" -Xlinker -rpath -Xlinker "$lib/usr/lib"
            ;;
    esac
}

# XcodeGen puts API_URL (from .env, else the simulator's address of this computer) into the project's build
# setting, so Run in Xcode uses it too (#157). Run it through this script: project.yml reads it as ${API_URL}.
xcodegen_project() {
    command -v xcodegen >/dev/null 2>&1 || fail "xcodegen is not installed (make setup lists it)"
    load_api_url
    (cd ios && API_URL="${API_URL:-http://localhost:8000}" xcodegen generate --quiet)
}

xcode_build() {
    xcodegen_project
    (cd ios && xcodebuild -project App.xcodeproj -scheme App -configuration "$1" \
        -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO \
        ${API_URL:+"API_URL=$API_URL"} -quiet build)
}

ios() {
    case "$TASK" in
        install)
            swift_ok || return 0
            (cd ios/AppCore && swift package resolve)
            if has_xcode; then xcodegen_project; fi
            ;;
        test | coverage)
            swift_ok || return 0
            # shellcheck disable=SC2046 # one flag per line
            (cd ios/AppCore && swift test $(swift_test_flags))
            ;;
        typecheck)
            swift_ok || return 0
            # shellcheck disable=SC2046  # several flags, split on purpose
            (cd ios/AppCore && swift build --build-tests $(swift_test_flags))
            ;;
        lint)
            swift_ok || return 0
            # shellcheck disable=SC2086 # a list of paths
            (cd ios && swift format lint --strict --recursive $SWIFT_SOURCES)
            ;;
        format)
            swift_ok || return 0
            # shellcheck disable=SC2086
            (cd ios && swift format --in-place --recursive $SWIFT_SOURCES)
            ;;
        build)
            if has_xcode; then
                xcode_build Release
            else
                swift_ok || return 0
                say "no Xcode: building ios/AppCore only; the iOS app builds on macOS with Xcode"
                (cd ios/AppCore && swift build)
            fi
            ;;
        dev)
            has_xcode || fail "the iOS app runs from Xcode on macOS: install Xcode"
            xcodegen_project
            say "opening the project in Xcode: pick a simulator or your iPhone and press Run; it uses API_URL=${API_URL:-http://localhost:8000} (.env; run make dev again after changing it)"
            open ios/App.xcodeproj
            ;;
    esac
}

android() {
    case "$TASK" in
        install) gradle help --quiet ;;
        test) gradle testDebugUnitTest ;;
        coverage) gradle createDebugUnitTestCoverageReport ;;
        typecheck) gradle compileDebugKotlin compileDebugUnitTestKotlin ;;
        lint) gradle ktlintCheck lintDebug ;;
        format) gradle ktlintFormat ;;
        # rewrite android/app/gradle.lockfile and android/buildscript-gradle.lockfile after a library changes
        lock) gradle buildEnvironment :app:dependencies --write-locks ;;
        build)
            load_api_url
            gradle assembleRelease
            ;;
        dev)
            load_api_url
            say "installing the debug build on the running emulator or device (adb devices lists them)"
            gradle installDebug
            ;;
    esac
}

case "$TASK" in
    install | dev | build | test | coverage | lint | format | typecheck | lock) ;;
    *) fail "usage: sh scripts/native.sh install|dev|build|test|coverage|lint|format|typecheck|lock" ;;
esac

[ -d android ] || [ -d ios ] || fail "neither android/ nor ios/ is here ($ROOT)"
if [ -d android ]; then android; fi
if [ -d ios ]; then ios; fi
