// Headers about one connection, not the request (RFC 9110, 7.6.1): each hop sets its own. Node's fetch refuses
// connection, keep-alive, transfer-encoding, upgrade and expect outright, and sends the target's host itself.
const HOP_BY_HOP = [
	'connection',
	'keep-alive',
	'proxy-connection',
	'te',
	'trailer',
	'transfer-encoding',
	'upgrade',
	'expect',
	'host'
];

// Forwarding headers come from this server, not from the browser: a backend that limits or logs by address would
// otherwise take whatever address the browser claims (#103).
const FORWARDING = [
	'forwarded',
	'x-real-ip',
	'x-forwarded-for',
	'x-forwarded-host',
	'x-forwarded-proto',
	'x-forwarded-port',
	'x-forwarded-prefix'
];

function strip(headers: Headers, names: string[]): Headers {
	const out = new Headers(headers);
	const listed = (headers.get('connection') ?? '').split(',').map((name) => name.trim());
	for (const name of [...names, ...listed]) {
		if (/^[\w!#$%&'*+.^`|~-]+$/.test(name)) out.delete(name);
	}
	return out;
}

/**
 * Forward `request` to `target` (an origin) with the same method, path, query, headers, cookies and body, and
 * return the backend's answer: status, headers (Set-Cookie too) and body. Redirects go back to the browser.
 * `client` is the browser's address from getClientAddress(): the peer, or what adapter-node's ADDRESS_HEADER and
 * XFF_DEPTH say to trust behind a load balancer.
 */
export async function forward(
	request: Request,
	url: URL,
	target: string,
	call: typeof fetch = fetch,
	client?: string
): Promise<Response> {
	// Only /api/ goes to the backend, whatever path reaches this route.
	if (!url.pathname.startsWith('/api/')) {
		return Response.json(
			{ title: 'Not Found', status: 404 },
			{ status: 404, headers: { 'Content-Type': 'application/problem+json' } }
		);
	}
	const headers = strip(request.headers, [...HOP_BY_HOP, ...FORWARDING]);
	headers.set('x-forwarded-host', url.host);
	// The scheme a load balancer in front saw (only http or https), else this server's: Django's production settings
	// redirect a request they think came over http.
	const proto = request.headers.get('x-forwarded-proto');
	headers.set(
		'x-forwarded-proto',
		proto === 'https' || proto === 'http' ? proto : url.protocol.slice(0, -1)
	);
	if (client) headers.set('x-forwarded-for', client);
	let response: Response;
	try {
		response = await call(target + url.pathname + url.search, {
			method: request.method,
			headers,
			body: request.body,
			// Node's fetch needs it to send a streamed body.
			duplex: 'half',
			redirect: 'manual',
			signal: request.signal
		} as RequestInit);
	} catch (error) {
		console.error('API proxy: the backend did not answer:', target, error);
		return Response.json(
			{ title: 'Bad Gateway', status: 502, detail: 'The API did not answer.' },
			{ status: 502, headers: { 'Content-Type': 'application/problem+json' } }
		);
	}
	// fetch has decoded a compressed body already, so the backend's encoding and length no longer apply.
	return new Response(response.body, {
		status: response.status,
		statusText: response.statusText,
		headers: strip(response.headers, [...HOP_BY_HOP, 'content-encoding', 'content-length'])
	});
}
