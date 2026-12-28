import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'

// The /api handler with h3's helpers stood in for, so the test sees exactly what it hands to proxyRequest. The
// backend gets its own Host (h3 never forwards the browser's) and the browser's host and scheme in X-Forwarded-*,
// as from every web pack.
type Sent = { headers: Record<string, string> }
const proxyRequest = vi.fn(
  (_event: unknown, _url: string, _opts: Sent) => 'proxied',
)

function event(path: string, headers: Record<string, string>) {
  return { path, node: { req: { headers: { ...headers } } }, headers }
}

async function handler() {
  vi.resetModules()
  return (await import('../server/api/[...path]')).default as unknown as (
    e: ReturnType<typeof event>,
  ) => unknown
}

beforeEach(() => {
  proxyRequest.mockClear()
  vi.stubGlobal('defineEventHandler', (fn: unknown) => fn)
  vi.stubGlobal('createError', (e: { statusCode: number }) =>
    Object.assign(new Error('error'), e),
  )
  vi.stubGlobal(
    'getRequestHeader',
    (e: ReturnType<typeof event>, name: string) => e.headers[name],
  )
  vi.stubGlobal('getRequestProtocol', () => 'http')
  vi.stubGlobal('getRequestIP', () => '203.0.113.7')
  vi.stubGlobal(
    'getRequestHost',
    (e: ReturnType<typeof event>) => e.headers.host,
  )
  vi.stubGlobal('proxyRequest', proxyRequest)
  vi.stubEnv('API_PROXY_TARGET', 'http://backend:8000')
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('/api proxy', () => {
  test("sends the browser's host and scheme as forwarded headers, never its Host", async () => {
    const run = await handler()
    const e = event('/api/v1/things?page=2', {
      host: 'web.test',
      accept: 'application/json',
      'x-forwarded-host': 'evil.test',
      'x-forwarded-for': '198.51.100.1',
    })
    run(e)
    const [, url, opts] = proxyRequest.mock.calls[0]
    expect(url).toBe('http://backend:8000/api/v1/things?page=2')
    expect(opts.headers['x-forwarded-host']).toBe('web.test')
    expect(opts.headers['x-forwarded-proto']).toBe('http')
    expect(opts.headers['x-forwarded-for']).toBe('203.0.113.7')
    expect(opts.headers).not.toHaveProperty('host')
    // the browser's own forwarding headers are gone before h3 copies the rest
    expect(e.node.req.headers).not.toHaveProperty('x-forwarded-host')
    expect(e.node.req.headers).not.toHaveProperty('x-forwarded-for')
  })

  test('keeps the request on /api/ of the backend', async () => {
    const run = await handler()
    for (const path of ['/api/../admin', '//other.test/api/x', '/healthz']) {
      expect(() => run(event(path, { host: 'web.test' }))).toThrow()
    }
    expect(proxyRequest).not.toHaveBeenCalled()
  })
})
