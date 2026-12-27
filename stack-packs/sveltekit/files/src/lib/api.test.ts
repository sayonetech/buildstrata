import { afterEach, describe, expect, test, vi } from 'vitest';
import { API_URL, ApiError, api } from './api';

function answer(status: number, body?: unknown, type = 'application/json') {
	const fetch = vi.fn(() =>
		Promise.resolve(
			body === undefined
				? new Response(null, { status })
				: new Response(JSON.stringify(body), {
						status,
						headers: { 'Content-Type': type }
					})
		)
	);
	vi.stubGlobal('fetch', fetch);
	return fetch;
}

afterEach(() => {
	vi.unstubAllGlobals();
});

describe('api', () => {
	test('defaults to the local backend', () => {
		expect(API_URL).toBe('http://localhost:8000');
	});

	test('returns the JSON body', async () => {
		const fetch = answer(200, [{ id: 1 }]);
		await expect(api('/api/v1/things', {}, 'http://api.test')).resolves.toEqual([{ id: 1 }]);
		const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
		expect(url).toBe('http://api.test/api/v1/things');
		expect(new Headers(init.headers).get('Accept')).toContain('application/json');
	});

	test("uses the fetch it is given (a load function's)", async () => {
		const own = vi.fn(() => Promise.resolve(Response.json({ ok: true })));
		await expect(api('/api/v1/things', { fetch: own })).resolves.toEqual({ ok: true });
		expect(own).toHaveBeenCalledOnce();
	});

	test('sends JSON when there is a body', async () => {
		const fetch = answer(204);
		await expect(api('/api/v1/things', { method: 'POST', body: '{}' })).resolves.toBeUndefined();
		const [, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
		expect(new Headers(init.headers).get('Content-Type')).toBe('application/json');
	});

	test('throws the problem the backend sent', async () => {
		answer(
			404,
			{ title: 'Not Found', status: 404, detail: 'No such thing.' },
			'application/problem+json'
		);
		const error = await api('/api/v1/things/9').catch((e: unknown) => e);
		expect(error).toBeInstanceOf(ApiError);
		expect(error).toMatchObject({ status: 404, message: 'No such thing.' });
	});

	test('throws a plain error for a body that is not JSON', async () => {
		answer(502, 'Bad gateway', 'text/plain');
		await expect(api('/api/v1/things')).rejects.toMatchObject({
			status: 502,
			problem: null,
			message: 'Request failed with 502'
		});
	});
});
