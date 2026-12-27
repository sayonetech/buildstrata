import { json } from '@sveltejs/kit';

// Liveness for Docker and `make up`: 200 while the server answers. The app has no database to check.
export function GET() {
	return json({ status: 'ok' });
}
