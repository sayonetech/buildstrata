// Development reads this folder's .env (copied from .env.example). Values already in the environment win, so
// Docker Compose can point the app at its services. The Docker image (NODE_ENV=production) and the tests never
// read it. server.ts imports this file first.
import { existsSync } from 'node:fs';

if (process.env.NODE_ENV !== 'production' && existsSync('.env')) {
  process.loadEnvFile('.env');
}
