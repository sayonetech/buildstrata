import { afterEach, describe, expect, test, vi } from 'vitest'
import { ApiError, api } from '~/utils/api'

function answer(status: number, body?: unknown, type = 'application/json') {
  const fetch = vi.fn(() =>
    Promise.resolve(
      body === undefined
        ? new Response(null, { status })
        : new Response(JSON.stringify(body), {
            status,
            headers: { 'Content-Type': type },
          }),
    ),
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api', () => {
  test('returns the JSON body', async () => {
    const fetch = answer(200, [{ id: 1 }])
    await expect(
      api('/api/v1/things', {}, 'http://api.test/'),
    ).resolves.toEqual([{ id: 1 }])
    const [url, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('http://api.test/api/v1/things')
    expect(new Headers(init.headers).get('Accept')).toContain(
      'application/json',
    )
  })

  test('sends through the fetch it is given, to this origin', async () => {
    const send = vi.fn(() => Promise.resolve(Response.json({ ok: true })))
    await expect(api('/api/v1/ping', {}, '', send)).resolves.toEqual({
      ok: true,
    })
    const [url] = send.mock.calls[0] as unknown as [string]
    expect(url).toBe('/api/v1/ping')
  })

  test('sends JSON when there is a body', async () => {
    const fetch = answer(204)
    await expect(
      api('/api/v1/things', { method: 'POST', body: '{}' }, 'http://api.test'),
    ).resolves.toBeUndefined()
    const [, init] = fetch.mock.calls[0] as unknown as [string, RequestInit]
    expect(new Headers(init.headers).get('Content-Type')).toBe(
      'application/json',
    )
  })

  test('throws the problem the backend sent', async () => {
    answer(
      404,
      { title: 'Not Found', status: 404, detail: 'No such thing.' },
      'application/problem+json',
    )
    const error = await api('/api/v1/things/9', {}, 'http://api.test').catch(
      (e: unknown) => e,
    )
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, message: 'No such thing.' })
  })

  test('throws a plain error for a body that is not JSON', async () => {
    answer(502, 'Bad gateway', 'text/plain')
    await expect(
      api('/api/v1/things', {}, 'http://api.test'),
    ).rejects.toMatchObject({
      status: 502,
      problem: null,
      message: 'Request failed with 502',
    })
  })
})
