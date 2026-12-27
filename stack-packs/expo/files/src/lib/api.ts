import { apiUrl } from './config';

// An RFC 9457 problem document, as the backend sends it with an error status.
export type Problem = {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  instance?: string;
  [key: string]: unknown;
};

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem | undefined;

  constructor(status: number, problem?: Problem) {
    super(problem?.detail ?? problem?.title ?? `HTTP ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.problem = problem;
  }
}

// Calls the backend and returns its JSON. `path` starts with /, such as /api/v1/things.
// A response with an error status throws ApiError, with the problem document when the backend sent one.
export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  base: string = apiUrl(),
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json, application/problem+json');
  if (init.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(`${base}${path}`, { ...init, headers });
  const type = response.headers.get('Content-Type') ?? '';
  const isJson = type.includes('json');
  if (!response.ok) {
    const problem = isJson ? ((await response.json()) as Problem) : undefined;
    throw new ApiError(response.status, problem);
  }
  if (response.status === 204 || !isJson) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

// True when the backend answers its liveness route.
export async function backendIsUp(base?: string): Promise<boolean> {
  try {
    const body = await apiFetch<{ status?: string }>('/healthz', {}, base);
    return body?.status === 'ok';
  } catch {
    return false;
  }
}
