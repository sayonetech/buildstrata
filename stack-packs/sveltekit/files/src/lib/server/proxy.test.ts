import { describe, expect, test, vi } from 'vitest';
import { forward } from './proxy';

function backend(response: Response) {
	return vi.fn((url: string, init: RequestInit) => {
		void url;
		void init;
		return Promise.resolve(response);
	});
}

describe('forward', () => {
	test('keeps method, path, query, cookies and body; drops connection headers', async () => {
		const call = backend(Response.json({ ok: true }));
		const request = new Request('http://web.test/api/v1/things?page=2', {
			method: 'POST',
			headers: {
				Cookie: 'sessionid=1',
				'Content-Type': 'application/json',
				Connection: 'keep-alive, x-private',
				'X-Private': 'hop',
				Expect: '100-continue'
			},
			body: '{"name":"a"}'
		});
		const response = await forward(
			request,
			new URL(request.url),
			'http://api.test:8000',
			call as typeof fetch
		);
		expect(await response.json()).toEqual({ ok: true });
		const [url, init] = call.mock.calls[0];
		expect(url).toBe('http://api.test:8000/api/v1/things?page=2');
		expect(init.method).toBe('POST');
		expect(init.redirect).toBe('manual');
		const headers = new Headers(init.headers);
		expect(headers.get('Cookie')).toBe('sessionid=1');
		for (const name of ['connection', 'x-private', 'expect', 'host']) {
			expect(headers.has(name)).toBe(false);
		}
		expect(await new Response(init.body).text()).toBe('{"name":"a"}');
	});

	test('sends the address SvelteKit gives, never one the browser wrote', async () => {
		const call = backend(Response.json({}));
		const request = new Request('http://web.test/api/v1/things', {
			headers: {
				'X-Forwarded-For': '1.2.3.4',
				'X-Real-IP': '1.2.3.4',
				Forwarded: 'for=1.2.3.4',
				'X-Forwarded-Host': 'evil.test',
				'X-Forwarded-Proto': 'javascript'
			}
		});
		await forward(
			request,
			new URL(request.url),
			'http://api.test:8000',
			call as typeof fetch,
			'10.0.0.7'
		);
		const headers = new Headers(call.mock.calls[0][1].headers);
		expect(headers.get('X-Forwarded-For')).toBe('10.0.0.7');
		expect(headers.get('X-Real-IP')).toBeNull();
		expect(headers.get('Forwarded')).toBeNull();
		expect(headers.get('X-Forwarded-Host')).toBe('web.test');
		expect(headers.get('X-Forwarded-Proto')).toBe('http');
	});

	test("passes the backend's status and cookies back, not its encoding", async () => {
		const headers = new Headers({ 'Content-Encoding': 'gzip', 'Content-Length': '5' });
		headers.append('Set-Cookie', 'a=1');
		headers.append('Set-Cookie', 'b=2');
		const call = backend(new Response('nope', { status: 403, headers }));
		const request = new Request('http://web.test/api/v1/me');
		const response = await forward(
			request,
			new URL(request.url),
			'http://api.test',
			call as typeof fetch
		);
		expect(response.status).toBe(403);
		expect(response.headers.getSetCookie()).toEqual(['a=1', 'b=2']);
		expect(response.headers.has('Content-Encoding')).toBe(false);
	});

	test('answers 502 with a problem when the backend is down', async () => {
		const call = vi.fn(() => Promise.reject(new TypeError('fetch failed')));
		vi.spyOn(console, 'error').mockImplementation(() => {});
		const request = new Request('http://web.test/api/v1/me');
		const response = await forward(request, new URL(request.url), 'http://api.test', call);
		expect(response.status).toBe(502);
		expect(response.headers.get('Content-Type')).toBe('application/problem+json');
		vi.restoreAllMocks();
	});

	test('sends nothing outside /api/ to the backend', async () => {
		const call = backend(new Response('{}'));
		const request = new Request('http://web.test/api/../admin/');
		const response = await forward(
			request,
			new URL(request.url),
			'http://api.test',
			call as typeof fetch
		);
		expect(response.status).toBe(404);
		expect(call).not.toHaveBeenCalled();
	});
});
