/**
 * The backend client for this app: `const call = useApi(); await call<User[]>('/api/v1/users')`. Paths are relative:
 * server/api/[...path].ts forwards /api/** to the backend, so the browser only talks to this app's origin. During
 * server rendering the call goes to that route in-process (event.fetch), with the browser's cookies.
 */
export function useApi() {
  const send = useRequestEvent()?.fetch
  return <T>(path: string, init?: RequestInit) => api<T>(path, init, '', send)
}
