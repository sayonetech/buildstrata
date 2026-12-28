// One origin for the browser: every /api/** request goes on to the backend with its method, query, headers (cookies
// too) and body. API_PROXY_TARGET (scheme, host and port, no path) is read on each request, so it is set where the
// server runs, not at build time. It is server-only: the browser never sees it.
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
  return proxyRequest(event, url.href, {
    ...(accept ? { headers: { accept } } : {}),
    // A redirect goes back to the browser: the server never follows one to another host.
    fetchOptions: { redirect: 'manual' },
  })
})
