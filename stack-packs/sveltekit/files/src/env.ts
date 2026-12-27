import { defineEnvVars } from '@sveltejs/kit/env';

// The settings this app reads from its environment. A `public` one reaches the browser (`$app/env/public`):
// never put a secret in one. Without `static`, the value is read when the server starts, not at build time.
export const variables = defineEnvVars({
	PUBLIC_API_URL: {
		public: true,
		description: "The backend's address; http://localhost:8000 when unset.",
		schema: (value) => value || 'http://localhost:8000'
	}
});
