// The API is on this app's own origin: `vite`, `vite preview` and nginx in the image forward /api to the backend
// (API_PROXY_TARGET, read when they start, never built into the files), so cookies and same-origin rules just work.
export const API_URL = ''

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

/** Call the backend: `api<User[]>('/api/v1/users')`. JSON in and out; throws ApiError on a non-2xx answer. */
export async function api<T>(
  path: string,
  init: RequestInit = {},
  base: string = API_URL,
): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json, application/problem+json')
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${base}${path}`, { ...init, headers })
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
