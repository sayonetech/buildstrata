import { defineEnvVars } from '@sveltejs/kit/env';

// The settings this app reads from its environment. A `public` one reaches the browser (`$app/env/public`):
// never put a secret in one. Without `static`, the value is read when the server starts, not at build time.
export const variables = defineEnvVars({
	API_PROXY_TARGET: {
		description:
			"The backend's origin (scheme, host, port; no path) that /api/** is forwarded to; http://127.0.0.1:8000 when unset.",
		schema: (value) => {
			const url = new URL(value || 'http://127.0.0.1:8000');
			if (!['http:', 'https:'].includes(url.protocol) || url.pathname !== '/' || url.search) {
				throw new Error(
					`API_PROXY_TARGET must be an origin such as http://127.0.0.1:8000, not ${value}`
				);
			}
			return url.origin;
		}
	}
});
