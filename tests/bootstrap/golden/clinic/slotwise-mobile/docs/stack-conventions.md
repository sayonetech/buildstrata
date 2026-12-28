# Stack conventions

Flutter (stable SDK, Dart 3) with Material. Paths are relative to this project's folder.

## Commands

Run them in this folder.

- `flutter pub get`: install dependencies (writes `pubspec.lock`; commit it).
- `flutter run --dart-define-from-file=.env`: run the app on an emulator, simulator or device, with the settings from `.env`. Press `r` for hot reload, `R` for hot restart.
- `flutter test`: unit and widget tests in `test/`. `flutter test --coverage` writes `coverage/lcov.info`.
- `flutter analyze`: the Dart analyzer with `flutter_lints` (`analysis_options.yaml`); it is also the type check.
- `dart format lib test`: `dart format`.
- `flutter build appbundle` (Android, needs the Android SDK) and `flutter build ipa` (iOS, needs Xcode on macOS): store builds. Add `--dart-define-from-file=.env.production` or similar for each build's settings.

## Layout

- `lib/main.dart`: starts the app. `lib/src/app.dart`: the `MaterialApp`. `lib/src/screens/`: screens.
- `lib/src/config.dart`: where the backend is. `lib/src/api/api_client.dart`: `ApiClient` calls it (package `http`; `get`, `post`, `put`, `patch`, `delete`, JSON in and out) and throws `ApiException` with the backend's problem document (RFC 9457) on an error status. Pass a `MockClient` (`package:http/testing.dart`) in tests.
- `test/`: tests; they import the app as `package:app/...` (the Dart package is named `app`).
- `android/`, `ios/`: the native projects, committed.
- `android/fastlane/`, `ios/fastlane/`: the store upload lanes (E12). See "Release" below.

## Settings and the backend

`flutter run --dart-define-from-file=.env` reads `.env` (copy `.env.example`) and builds its values into the app with `--dart-define-from-file`; the code reads them with `String.fromEnvironment`. They can be unpacked from the app: never put a secret in one. Tests do not read `.env`.

`API_URL` is the backend, `http://localhost:8000` by default, which the iOS simulator reaches. The Android emulator reaches this computer at `http://10.0.2.2:8000`; a phone needs this computer's address on the local network. Production uses `https://`.

What the native projects allow:

- `android/app/src/main/AndroidManifest.xml` asks for `android.permission.INTERNET`, so a release build can reach the backend (`flutter create` puts it only in the debug and profile manifests, for the Flutter tool).
- Plain `http://` is allowed in Android debug builds only: `android:usesCleartextTraffic="true"` in `android/app/src/debug/AndroidManifest.xml`. Release builds keep Android's default, `https://` only.
- On iOS, `ios/Runner/Info.plist` sets `NSAppTransportSecurity` / `NSAllowsLocalNetworking`: plain `http://` to `localhost`, `.local` names and IP addresses only; every other host still needs `https://`. iOS has one `Info.plist` for every build, so this one is in release builds too. It opens no internet host to plain `http://`; remove it if the app never talks to a local address in production.
- `ApiClient` uses the `http` package's default client (`dart:io`), which does not apply these two platform rules; a native client (`cupertino_http`, `cronet_http`) and a web view do. Keep production on `https://` either way.

## Minimum OS versions

iOS 15 (`IPHONEOS_DEPLOYMENT_TARGET` in `ios/Runner.xcodeproj/project.pbxproj`) and Android 8, API 26 (`minSdk` in `android/app/build.gradle.kts`), as E9 asks.

Raising a minimum later is a one-line change in each file (iOS: every `IPHONEOS_DEPLOYMENT_TARGET` line); going below Flutter's own minimum is not possible.

## Rules

- Add a package with `flutter pub add <name>` and commit `pubspec.lock`.
- Run `dart format lib test`, `flutter analyze` and `flutter test` before a pull request.

## Release (Fastlane)

As the Flutter deployment guide sets it up, each platform folder has its own `Gemfile` and `fastlane/`. `android/fastlane/Fastfile` has `beta` (Play internal track) and `release` (Play production, as a draft); `ios/fastlane/Fastfile` has `beta` (TestFlight) and `release` (App Store Connect, not submitted for review). Build first, then upload:

```sh
flutter build appbundle
cd android && bundle install && bundle exec fastlane beta
flutter build ipa
cd ios && bundle install && bundle exec fastlane beta
```

They read the store credentials from the environment, never from a file in the repo: `PLAY_JSON_KEY` (a Google Play service account key, as JSON) for Android; `ASC_KEY_ID`, `ASC_ISSUER_ID` and `ASC_KEY_CONTENT` (an App Store Connect API key) for iOS. `APP_ID` is the store id.

## Not built yet (TODO)

- TODO: set your own store id. `flutter create` used `com.example.app`: change `applicationId` in `android/app/build.gradle.kts`, `PRODUCT_BUNDLE_IDENTIFIER` in `ios/Runner.xcodeproj/project.pbxproj`, and the name people see (`android:label`, `CFBundleDisplayName`).
- TODO: store credentials and signing. Create the App Store Connect API key and the Play service account and keep them in the CI secret store; set the Android upload key (`android/key.properties`, never committed) and iOS code signing (`match`, see `ios/fastlane/Fastfile`). The CI job that runs the lanes on a tag is not generated.
- TODO: build flavours (dev + staging + prod) are not generated: add Android product flavours and iOS schemes, or one `.env` file per flavour passed with `--dart-define-from-file`.
- TODO: push notifications (FCM) are not set up.
- TODO: offline support (Read cache) is not built.
- TODO: state management (Riverpod) is not set up; the screen uses a plain `FutureBuilder`.
- TODO: deep links (Universal links + App links) and a router (such as `go_router`) are not set up.
- TODO: over-the-air updates with Shorebird are not set up.
- TODO: integration tests on a device (`integration_test`) are not generated.
