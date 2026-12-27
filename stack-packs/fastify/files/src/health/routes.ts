import type { FastifyInstance } from 'fastify';
import { readiness } from './health.service.ts';
import type { Probes } from './probes.ts';

// Probes for load balancers, Docker and Kubernetes, outside /api: /healthz (the process answers) and /readyz
// (it can serve: every backing service answers). Not rate-limited and not in the API document.
export function healthRoutes(probes: Probes) {
  return async (app: FastifyInstance): Promise<void> => {
    /** Liveness: checks nothing else, so a slow database never restarts the app. */
    app.get('/healthz', { schema: { hide: true } }, async () => ({
      status: 'ok',
    }));

    /** Readiness: 503 with each check's status when one fails. */
    app.get('/readyz', { schema: { hide: true } }, async (request, reply) => {
      const result = await readiness(probes.checks, request.log);
      return reply.status(result.status === 'ok' ? 200 : 503).send(result);
    });
  };
}
