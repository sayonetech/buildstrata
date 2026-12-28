// The settings the app is built with. Angular builds them into the bundle, so every value here reaches the
// browser: never put a secret here. For another environment, add a file and a `fileReplacements` entry in
// angular.json.
export const environment = {
  // Where the API is: '' is this app's own origin. `ng serve` (proxy.conf.mjs) and the image's nginx forward /api to
  // the backend, whose address (API_PROXY_TARGET) is read when they start and is never built into the bundle.
  apiUrl: '',
};
