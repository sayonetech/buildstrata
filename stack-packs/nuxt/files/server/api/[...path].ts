// One origin for the browser: every /api/** request goes on to the backend with its method, query, headers (cookies
// too) and body. API_PROXY_TARGET (scheme, host and port, no path) is read on each request, so it is set where the
// server runs, not at build time. It is server-only: the browser never sees it.
// Forwarding headers come from this server, not from the browser: a backend that limits or logs by address would
// otherwise take whatever address the browser claims (#103).
const FORWARDING = [
  'forwarded',
  'x-real-ip',
  'x-forwarded-for',
  'x-forwarded-host',
  'x-forwarded-proto',
  'x-forwarded-port',
  'x-forwarded-prefix',
]

export default defineEventHandler((event) => {
  const base = new URL(process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000')
  // Resolve the path first: event.path is raw, and `/api/../admin` or `//other.host/api/` must not leave /api/ on the
  // backend. The resolved URL keeps the /api prefix and the query string.
  const url = new URL(event.path, base)
  if (url.origin !== base.origin || !url.pathname.startsWith('/api/')) {
    throw createError({ statusCode: 404 })
  }
  // h3 leaves Accept out of the forwarded headers; the backend picks JSON or problem+json from it.
  const accept = getRequestHeader(event, 'accept')
  // The scheme a load balancer in front saw (only http or https), else this server's: Django's production settings
  // redirect a request they think came over http.
  const sent = getRequestHeader(event, 'x-forwarded-proto')
  const proto =
    sent === 'https' || sent === 'http' ? sent : getRequestProtocol(event)
  // The peer's address. Behind a load balancer that sets X-Forwarded-For, API_PROXY_TRUST_FORWARDED=true passes its
  // chain on too; never without one, as the browser could write anything.
  const chain = getRequestHeader(event, 'x-forwarded-for')
  const peer = getRequestIP(event)
  const forwardedFor =
    process.env.API_PROXY_TRUST_FORWARDED === 'true' && chain
      ? [chain, peer].filter(Boolean).join(', ')
      : peer
  const host = getRequestHost(event)
  // h3 copies the request's headers as they are: take the browser's forwarding headers out first.
  for (const name of FORWARDING)
    Reflect.deleteProperty(event.node.req.headers, name)
  return proxyRequest(event, url.href, {
    headers: {
      ...(accept ? { accept } : {}),
      'x-forwarded-host': host,
      'x-forwarded-proto': proto,
      ...(forwardedFor ? { 'x-forwarded-for': forwardedFor } : {}),
    },
    // A redirect goes back to the browser: the server never follows one to another host.
    fetchOptions: { redirect: 'manual' },
  })
})
