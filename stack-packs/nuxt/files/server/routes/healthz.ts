// The health check: 200 while the server runs. It checks nothing else, so a slow backend never marks this app down.
export default defineEventHandler(() => ({ status: 'ok' }))
