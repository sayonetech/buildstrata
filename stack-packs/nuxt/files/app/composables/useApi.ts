/** The backend client for this app: `const call = useApi(); await call<User[]>('/api/v1/users')`. */
export function useApi() {
  const { apiUrl } = useRuntimeConfig().public
  return <T>(path: string, init?: RequestInit) => api<T>(path, init, apiUrl)
}
