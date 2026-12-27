/// Where the backend is.
///
/// `flutter run --dart-define-from-file=.env` sets API_URL from .env (see .env.example). The default is the
/// backend on this computer, which the iOS simulator reaches. The Android emulator needs
/// http://10.0.2.2:8000 and a phone needs this computer's network address.
const defaultApiUrl = 'http://localhost:8000';

const _apiUrlDefine = String.fromEnvironment('API_URL');

/// The backend's address without a trailing slash; [value] defaults to the API_URL define.
String apiUrl([String value = _apiUrlDefine]) {
  final url = value.trim().isEmpty ? defaultApiUrl : value.trim();
  return url.replaceFirst(RegExp(r'/+$'), '');
}
