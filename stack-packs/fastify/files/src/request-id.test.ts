import { expect, it } from 'vitest';
import { requestId } from './request-id.ts';

it('keeps a valid incoming id and replaces anything else', () => {
  expect(requestId('lb-1234@edge')).toBe('lb-1234@edge');
  for (const bad of [undefined, '', 'a b', 'x'.repeat(256), ['a']]) {
    expect(requestId(bad)).toMatch(/^[0-9a-f-]{36}$/);
  }
});
