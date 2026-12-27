import type { ConfigContext, ExpoConfig } from 'expo/config';

// app.json holds the app's settings; this file adds what differs per build. APP_ID is the iOS bundle
// identifier and the Android package. TODO: set your own reverse-domain id before the first store build.
const APP_ID = process.env.APP_ID ?? 'com.example.app';

export default ({ config }: ConfigContext): ExpoConfig => ({
  ...config,
  name: config.name ?? 'app',
  slug: config.slug ?? 'app',
  ios: { ...config.ios, bundleIdentifier: APP_ID },
  android: { ...config.android, package: APP_ID },
});
