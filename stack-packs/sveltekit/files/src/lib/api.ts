import { PUBLIC_API_URL } from '$app/env/public';

// The backend's address, from PUBLIC_API_URL (src/env.ts).
export const API_URL = PUBLIC_API_URL.replace(/\/+$/, '');

/** An RFC 9457 problem document, as the backend sends for every error. */
export type Problem = {
	type?: string;
	title?: string;
	status?: number;
	detail?: string;
	code?: string;
	request_id?: string | null;
};

/** A response that was not 2xx; `problem` holds the backend's problem+json body when it sent one. */
export class ApiError extends Error {
	readonly status: number;
	readonly problem: Problem | null;

	constructor(status: number, problem: Problem | null) {
		super(problem?.detail || problem?.title || `Request failed with ${status}`);
		this.name = 'ApiError';
		this.status = status;
		this.problem = problem;
	}
}

/**
 * Call the backend: `api<User[]>('/api/v1/users')`. JSON in and out; throws ApiError on a non-2xx answer. In a
 * `load` function pass its `fetch` as `init.fetch`, so SvelteKit can reuse the answer in the browser.
 */
export async function api<T>(
	path: string,
	init: RequestInit & { fetch?: typeof fetch } = {},
	base: string = API_URL
): Promise<T> {
	const { fetch: call = fetch, ...rest } = init;
	const headers = new Headers(rest.headers);
	headers.set('Accept', 'application/json, application/problem+json');
	if (rest.body !== undefined && !headers.has('Content-Type')) {
		headers.set('Content-Type', 'application/json');
	}
	const response = await call(`${base}${path}`, { ...rest, headers });
	if (!response.ok) {
		const type = response.headers.get('Content-Type') ?? '';
		const problem = type.includes('json') ? ((await response.json()) as Problem) : null;
		throw new ApiError(response.status, problem);
	}
	if (response.status === 204) {
		return undefined as T;
	}
	return (await response.json()) as T;
}
