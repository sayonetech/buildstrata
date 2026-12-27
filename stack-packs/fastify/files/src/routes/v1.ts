import type { FastifyPluginAsyncTypebox } from '@fastify/type-provider-typebox';
import { Type } from 'typebox';

// Version 1 of the API, served under /api/v1 (app.ts). Each route declares its schema: Fastify checks requests
// and shapes responses with it, and @fastify/swagger turns it into the OpenAPI document. A feature gets its own
// file beside this one, registered here.
export const v1: FastifyPluginAsyncTypebox = async (app) => {
  app.get(
    '/ping',
    {
      schema: {
        summary: 'Check that the API answers',
        tags: ['meta'],
        response: { 200: Type.Object({ pong: Type.Boolean() }) },
      },
    },
    async () => ({ pong: true }),
  );
};
