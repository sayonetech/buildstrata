// One origin for the browser: it calls /api/... on this app, and this route forwards the request, cookies and body
// included, to the backend and streams the answer back. API_PROXY_TARGET (scheme, host and port, server only) is
// read on every request, so one build runs against any backend. Not proxy.ts with NextResponse.rewrite: that cuts
// a body over 10 MB short without an error, and shows the browser the backend's address in a response header.

const FALLBACK_TARGET = "http://127.0.0.1:8000";
// Hop-by-hop headers belong to one connection, and fetch sets its own. Content-Length goes on: a server without
// chunked uploads (Django's runserver) reads no body without it. fetch decodes a compressed answer, so the encoding
// and length the backend sent no longer fit the body.
const REQUEST_SKIP = [
  "host",
  "connection",
  "keep-alive",
  "transfer-encoding",
  "te",
  "upgrade",
  "expect",
];
// Forwarding headers come from this server, not from the browser: a backend that limits or logs by address would
// otherwise take whatever address the browser claims (#103).
const FORWARDING = [
  "forwarded",
  "x-real-ip",
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-forwarded-port",
  "x-forwarded-prefix",
];
const RESPONSE_SKIP = [
  "connection",
  "keep-alive",
  "transfer-encoding",
  "content-encoding",
  "content-length",
];

async function forward(request: Request): Promise<Response> {
  const target = (process.env.API_PROXY_TARGET || FALLBACK_TARGET).replace(
    /\/+$/,
    "",
  );
  const url = new URL(request.url);
  // Only /api/ goes to the backend, whatever path reaches this handler.
  if (!url.pathname.startsWith("/api/")) {
    return Response.json(
      { title: "Not Found", status: 404 },
      { status: 404, headers: { "Content-Type": "application/problem+json" } },
    );
  }
  const headers = new Headers(request.headers);
  for (const name of [...REQUEST_SKIP, ...FORWARDING]) headers.delete(name);
  headers.set("X-Forwarded-Host", request.headers.get("host") ?? url.host);
  // The scheme a load balancer in front saw (only http or https), else this server's: Django's production settings
  // redirect a request they think came over http.
  const proto = request.headers.get("x-forwarded-proto");
  headers.set(
    "X-Forwarded-Proto",
    proto === "https" || proto === "http" ? proto : url.protocol.slice(0, -1),
  );
  // A route handler does not see the client's address. Behind a load balancer that sets X-Forwarded-For, set
  // API_PROXY_TRUST_FORWARDED=true to pass its value on; never without one, as the browser could write anything.
  const chain = request.headers.get("x-forwarded-for");
  if (process.env.API_PROXY_TRUST_FORWARDED === "true" && chain) {
    headers.set("X-Forwarded-For", chain);
  }
  const init: RequestInit & { duplex: "half" } = {
    method: request.method,
    headers,
    // Streamed, not buffered: Node's fetch needs duplex "half" for that.
    body:
      request.method === "GET" || request.method === "HEAD"
        ? null
        : request.body,
    duplex: "half",
    redirect: "manual",
  };
  let upstream: Response;
  try {
    upstream = await fetch(`${target}${url.pathname}${url.search}`, init);
  } catch {
    return Response.json(
      { title: "Bad Gateway", status: 502, detail: "The API did not answer." },
      { status: 502, headers: { "Content-Type": "application/problem+json" } },
    );
  }
  const answer = new Headers(upstream.headers);
  for (const name of RESPONSE_SKIP) answer.delete(name);
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: answer,
  });
}

export {
  forward as GET,
  forward as HEAD,
  forward as POST,
  forward as PUT,
  forward as PATCH,
  forward as DELETE,
  forward as OPTIONS,
};
