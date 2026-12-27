import { afterEach, expect, test, vi } from 'vitest'
import { useApi } from '~/composables/useApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

test('calls the backend from the runtime config (NUXT_PUBLIC_API_URL)', async () => {
  const fetch = vi.fn(() => Promise.resolve(Response.json({ ok: true })))
  vi.stubGlobal('fetch', fetch)
  await expect(useApi()('/api/v1/ping')).resolves.toEqual({ ok: true })
  const [url] = fetch.mock.calls[0] as unknown as [string]
  expect(url).toBe('http://localhost:8000/api/v1/ping')
})
