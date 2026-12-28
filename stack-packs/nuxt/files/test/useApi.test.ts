import { afterEach, expect, test, vi } from 'vitest'
import { useApi } from '~/composables/useApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

test('calls the backend on this origin (server/api forwards /api/**)', async () => {
  const fetch = vi.fn(() => Promise.resolve(Response.json({ ok: true })))
  vi.stubGlobal('fetch', fetch)
  await expect(useApi()('/api/v1/ping?x=1')).resolves.toEqual({ ok: true })
  const [url] = fetch.mock.calls[0] as unknown as [string]
  expect(url).toBe('/api/v1/ping?x=1')
})
