# 0038: The Expo pack enforces the answered minimum Android version

- Status: Accepted
- Date: 2026-12-28
- Issue: [#106](https://github.com/sayonetech/buildstrata/issues/106) (item 1), [#108](https://github.com/sayonetech/buildstrata/issues/108)

## Context

E9 sets the minimum OS versions: "iOS 15 / Android 8 (API 26)" by default, or "iOS 16 / Android 10 (API 29)". Expo SDK
58 builds for Android API 24 and iOS 16.4 by default (docs.expo.dev, seen 2026-12-28), so the generated app ran on
older Android versions than the answer allows, and its docs carry a TODO. Raising the Android minimum in an Expo app
takes the `expo-build-properties` config plugin, an Expo package not in the pack yet.

## Decision

The Expo pack adds `expo-build-properties` (pinned, like the pack's other packages) and sets `android.minSdkVersion`
from E9: 26 or 29. "Latest two major versions" keeps the TODO, because it has no fixed number. The iOS minimum stays
Expo's 16.4, which is above both of E9's iOS answers. The docs say so, as they do now. The maintainer decided this
on 2026-12-28.

## Consequences

- The generated Android app refuses to install below the answered version, as the answer says.
- One more dependency to pin and update with the Expo SDK.
