import { jest } from '@jest/globals';
import { OTLPLogExporter } from '@opentelemetry/exporter-logs-otlp-http';
import { render, screen, waitFor, within } from '@testing-library/react';
import { rest } from 'msw';
import { setupServer } from 'msw/node';
import { configurationHandlers, shellConfig } from './__TESTS__/configurationHandlers';
import App from './FederatedApp';
import { waitForLoadingToFinish } from './navbar/__TESTS__/utils';
import { queryClient, queryClientV5 } from './QueryClientProvider';
import './navbar/index';

const server = setupServer(...configurationHandlers);

jest.mock('@opentelemetry/exporter-logs-otlp-http', () => {
  const { InMemoryLogRecordExporter } =
    jest.requireActual<typeof import('@opentelemetry/sdk-logs')>('@opentelemetry/sdk-logs');
  return { OTLPLogExporter: jest.fn(() => new InMemoryLogRecordExporter()) };
});

const mockOIDCProvider = () => {
  // This is a hack to workarround the following issue : MSW return lower cased content-type header,
  // oidc-client is internally using XMLHttpRequest to perform queries and retrieve response header Content-Type using 'XMLHttpRequest.prototype.getResponseHeader'.
  // XMLHttpRequest.prototype.getResponseHeader is case sensitive and hence when receiving a response with header content-type it is not mapping it to Content-Type
  const caseSensitiveGetResponseHeader = XMLHttpRequest.prototype.getResponseHeader;

  XMLHttpRequest.prototype.getResponseHeader = function (header) {
    if (header === 'Content-Type') {
      return caseSensitiveGetResponseHeader.call(this, 'content-type');
    }

    return caseSensitiveGetResponseHeader.call(this, header);
  };
};

jest.setTimeout(30_000);

describe('FederatedApp', () => {
  beforeAll(() =>
    server.listen({
      onUnhandledRequest: 'error',
    }),
  );
  beforeEach(() => {
    jest.resetModules();
    queryClient.setDefaultOptions({
      queries: {
        // ✅ turns retries off
        retry: false,
      },
    });
    queryClientV5.setDefaultOptions({ queries: { retry: false } });
  });
  afterEach(() => {
    server.resetHandlers();
    queryClient.clear();
    queryClientV5.clear();
  });
  afterAll(() => server.close());
  it('should display a loading state when resolving its configuration', () => {
    //E
    render(<App />);
    //V
    expect(screen.queryByLabelText('loading')).toBeInTheDocument();
  });
  it('should display an error state when it failed to resolves its configuration', async () => {
    //S
    server.use(
      rest.get('http://localhost/shell/config.json', (req, res, ctx) => {
        return res(ctx.status(500));
      }),
    );
    render(<App />);
    //E
    await waitForLoadingToFinish();
    //V
    expect(screen.queryByText('Unexpected Error')).toBeInTheDocument();
  });
  it('should display the navbar when it resolved its configuration', async () => {
    //S
    render(<App />);
    //E
    await waitFor(() => expect(screen.getByRole('navigation')).toBeInTheDocument());
    //V
    let navbar = screen.getByRole('navigation');
    expect(navbar).toBeInTheDocument();

    await waitFor(
      () => {
        navbar = screen.getByRole('navigation');

        return expect(within(navbar).getByText(/Platform/i)).toBeInTheDocument();
      },
      { timeout: 5000 },
    );

    expect(within(navbar).getByText(/Platform/i)).toBeInTheDocument();
    expect(within(navbar).getByText(/Alerts/i)).toBeInTheDocument();
  });

  it('sends no page views when the configuration names no logs endpoint', async () => {
    render(<App />);
    await waitFor(() => expect(screen.getByRole('navigation')).toBeInTheDocument());

    expect(OTLPLogExporter).not.toHaveBeenCalled();
  });
  it('sends page views to the logs endpoint the configuration names', async () => {
    server.use(
      rest.get('http://localhost/shell/config.json', (req, res, ctx) => {
        return res(ctx.json({ ...shellConfig, telemetryLogsUrl: '/api/maestro/otlp/v1/logs' }));
      }),
    );
    render(<App />);
    await waitFor(() => expect(screen.getByRole('navigation')).toBeInTheDocument());

    expect(OTLPLogExporter).toHaveBeenCalledWith({ url: '/api/maestro/otlp/v1/logs' });
  });
});
