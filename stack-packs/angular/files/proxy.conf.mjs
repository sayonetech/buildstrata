// `ng serve` forwards /api to the backend, so the browser stays on one origin and cookies just work (#103).
// API_PROXY_TARGET is the backend's origin with no path, read when the dev server starts. changeOrigin false keeps
// this origin's Host, which the backend expects. The image's nginx does the same (nginx/api.conf.template).
export default {
  '/api': {
    target: process.env['API_PROXY_TARGET'] || 'http://127.0.0.1:8000',
    changeOrigin: false,
    xfwd: true,
  },
};
