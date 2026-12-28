/** An RFC 9457 problem document, as the backend sends for every error. */
export type Problem = {
  type?: string
  title?: string
  status?: number
  detail?: string
  code?: string
  request_id?: string | null
}

/** A response that was not 2xx; `problem` holds the backend's problem+json body when it sent one. */
export class ApiError extends Error {
  readonly status: number
  readonly problem: Problem | null

  constructor(status: number, problem: Problem | null) {
    super(problem?.detail || problem?.title || `Request failed with ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.problem = problem
  }
}

/**
 * Call the backend at `base` (`''`: this app's origin) with `send` (`fetch` by default): JSON in and out; throws
 * ApiError on a non-2xx answer. In components and pages use `useApi()`, which works in the browser and on the server.
 */
export async function api<T>(
  path: string,
  init: RequestInit = {},
  base: string,
  send: (input: string, init: RequestInit) => Promise<Response> = fetch,
): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json, application/problem+json')
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await send(`${base.replace(/\/+$/, '')}${path}`, {
    ...init,
    // A plain object: Nitro's event.fetch spreads it, and a spread Headers object is empty.
    headers: Object.fromEntries(headers),
  })
  if (!response.ok) {
    const type = response.headers.get('Content-Type') ?? ''
    const problem = type.includes('json')
      ? ((await response.json()) as Problem)
      : null
    throw new ApiError(response.status, problem)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}
