import { render, screen } from '@testing-library/react-native';

import HomeScreen from '@/app/index';

const fetchMock = jest.fn();

beforeEach(() => {
  fetchMock.mockReset();
  globalThis.fetch = fetchMock;
});

function health(status: number, body: unknown) {
  return {
    ok: status === 200,
    status,
    headers: new Headers({ 'Content-Type': 'application/json' }),
    json: async () => body,
  } as Response;
}

test('shows that the backend is up', async () => {
  fetchMock.mockResolvedValue(health(200, { status: 'ok' }));
  await render(<HomeScreen />);
  expect(screen.getByRole('header')).toHaveTextContent('Home');
  expect(await screen.findByText('The backend is up')).toBeOnTheScreen();
});

test('says when the backend cannot be reached', async () => {
  fetchMock.mockRejectedValue(new TypeError('Network request failed'));
  await render(<HomeScreen />);
  expect(await screen.findByText('The backend cannot be reached')).toBeOnTheScreen();
});
