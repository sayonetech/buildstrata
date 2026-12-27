// Where the backend is. Expo builds EXPO_PUBLIC_* values from .env into the app (see .env.example); the
// default is the backend on this computer, which an iOS simulator reaches. The Android emulator needs
// http://10.0.2.2:8000 and a phone needs this computer's network address.
export const DEFAULT_API_URL = 'http://localhost:8000';

export function apiUrl(value: string | undefined = process.env.EXPO_PUBLIC_API_URL): string {
  const url = value?.trim() || DEFAULT_API_URL;
  return url.replace(/\/+$/, '');
}
