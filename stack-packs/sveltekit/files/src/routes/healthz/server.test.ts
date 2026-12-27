import { expect, test } from 'vitest';
import { GET } from './+server';

test('health returns ok', async () => {
	const response = GET();
	expect(response.status).toBe(200);
	expect(await response.json()).toEqual({ status: 'ok' });
});
