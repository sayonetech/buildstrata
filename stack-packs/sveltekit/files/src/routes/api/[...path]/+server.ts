import { API_PROXY_TARGET } from '$app/env/private';
import { forward } from '#lib/server/proxy.ts';
import type { RequestHandler } from './$types';

// One origin for the browser: every method on /api/** goes to the backend at API_PROXY_TARGET (src/env.ts). The
// same route serves `vite dev`, `vite preview` and the Node build, and a load function's `fetch('/api/...')`.
export const fallback: RequestHandler = ({ request, url, getClientAddress }) =>
	forward(request, url, API_PROXY_TARGET, fetch, getClientAddress());
