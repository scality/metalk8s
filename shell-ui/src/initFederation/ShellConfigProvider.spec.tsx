import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { rest } from 'msw';
import { setupServer } from 'msw/node';
import { ShellConfigProvider, useShellConfig } from './ShellConfigProvider';

const shellConfigUrl = 'http://shell.test/shell/config.json';
const server = setupServer(rest.get(shellConfigUrl, (req, res, ctx) => res(ctx.json({ productName: 'Test product' }))));

const ConfigProbe = () => {
  const { config, status } = useShellConfig();
  return (
    <span>
      {config.productName} {status}
    </span>
  );
};

const renderProvider = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ShellConfigProvider shellConfigUrl={shellConfigUrl}>
        <ConfigProbe />
      </ShellConfigProvider>
    </QueryClientProvider>,
  );

describe('ShellConfigProvider', () => {
  beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
  afterEach(() => server.resetHandlers());
  afterAll(() => server.close());

  it('shows a loader, then hands the loaded config to its children with a success status', async () => {
    renderProvider();

    expect(screen.getByLabelText('loading')).toBeInTheDocument();
    expect(await screen.findByText('Test product success')).toBeInTheDocument();
  });

  it('keeps its children hidden when the config file fails to load', async () => {
    server.use(rest.get(shellConfigUrl, (req, res, ctx) => res(ctx.status(500))));

    renderProvider();

    await screen.findByText(/unexpected error/i);
    expect(screen.queryByText(/Test product/)).not.toBeInTheDocument();
  });
});
