// `ng serve` forwards /api to the backend, so the browser stays on one origin and cookies just work (#103).
// API_PROXY_TARGET is the backend's origin with no path, read when the dev server starts. The backend gets its own
// Host, as from every web pack; xfwd sends the browser's host and scheme in X-Forwarded-Host and -Proto. The image's
// nginx does the same (nginx/api.conf.template).
export default {
  '/api': {
    target: process.env['API_PROXY_TARGET'] || 'http://127.0.0.1:8000',
    changeOrigin: true,
    xfwd: true,
  },
};
