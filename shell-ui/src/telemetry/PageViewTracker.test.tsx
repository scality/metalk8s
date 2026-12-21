import type { InMemoryLogRecordExporter } from '@opentelemetry/sdk-logs';
import { RoutePatternProvider, Routes } from '@scality/core-ui/dist/components/routes/Routes.component';
import { emitUIEvent } from '@scality/core-ui/dist/telemetry';
import { act, render, waitFor } from '@testing-library/react';
import { MemoryRouter, type NavigateFunction, Route, useNavigate } from 'react-router';
import { PageViewTracker } from './PageViewTracker';

const LOGS_URL = '/api/maestro/otlp/v1/logs';

jest.mock('@opentelemetry/exporter-logs-otlp-http', () => {
  const { InMemoryLogRecordExporter } = jest.requireActual('@opentelemetry/sdk-logs');
  return { OTLPLogExporter: jest.fn(() => new InMemoryLogRecordExporter()) };
});
const { OTLPLogExporter } = jest.requireMock('@opentelemetry/exporter-logs-otlp-http');
const latestExporter = (): InMemoryLogRecordExporter => OTLPLogExporter.mock.results.at(-1).value;

let navigate: NavigateFunction;
const CaptureNavigate = () => {
  navigate = useNavigate();
  return null;
};

const hidePage = () => {
  Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
};

const sinkSlot = (): { sink: unknown } =>
  (globalThis as Record<symbol, { sink: unknown }>)[Symbol.for('@scality/core-ui/ui-event-sink/v1')];

describe('PageViewTracker', () => {
  afterEach(() => {
    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
  });

  it('emits one ui.page_view record per route pattern change, with only url.template', async () => {
    render(
      <MemoryRouter initialEntries={['/nodes?sort=name']}>
        <RoutePatternProvider>
          <CaptureNavigate />
          <PageViewTracker logsUrl={LOGS_URL} />
          <Routes>
            <Route path="/nodes" element={null} />
            <Route path="/nodes/:name/*" element={null} />
          </Routes>
        </RoutePatternProvider>
      </MemoryRouter>,
    );

    await act(async () => navigate('/nodes/node-1/overview'));
    await act(async () => navigate('/nodes/node-2/overview'));
    act(hidePage);

    await waitFor(() => expect(latestExporter().getFinishedLogRecords()).toHaveLength(2));
    const records = latestExporter().getFinishedLogRecords();
    expect(records.map((record) => record.eventName)).toEqual(['ui.page_view', 'ui.page_view']);
    expect(records.map((record) => record.attributes)).toEqual([
      { 'url.template': '/nodes' },
      { 'url.template': '/nodes/:name/*' },
    ]);
    expect(records[0].instrumentationScope.name).toBe('shell-ui');
    expect(records[0].resource.attributes).toEqual({ 'service.name': 'shell-ui' });
    expect(OTLPLogExporter).toHaveBeenCalledWith({ url: LOGS_URL });
  });

  it('emits nothing while no core-ui Routes reports a pattern', async () => {
    render(
      <MemoryRouter initialEntries={['/nodes']}>
        <RoutePatternProvider>
          <PageViewTracker logsUrl={LOGS_URL} />
        </RoutePatternProvider>
      </MemoryRouter>,
    );

    act(hidePage);
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)));
    expect(latestExporter().getFinishedLogRecords()).toHaveLength(0);
  });

  it('forwards core-ui usage events, keeping the route they carry', async () => {
    render(
      <MemoryRouter initialEntries={['/nodes']}>
        <RoutePatternProvider>
          <PageViewTracker logsUrl={LOGS_URL} />
          <Routes>
            <Route path="/nodes" element={null} />
          </Routes>
        </RoutePatternProvider>
      </MemoryRouter>,
    );
    await waitFor(() => expect(latestExporter()).toBeDefined());

    act(() => {
      emitUIEvent('ui.modal_action', { 'modal.outcome': 'closed' });
      emitUIEvent('ui.modal_action', { 'url.template': '/nodes/:name', 'modal.outcome': 'success' });
    });
    act(hidePage);

    await waitFor(() => expect(latestExporter().getFinishedLogRecords()).toHaveLength(3));
    const records = latestExporter()
      .getFinishedLogRecords()
      .filter((record) => record.eventName === 'ui.modal_action');
    expect(records.map((record) => record.attributes)).toEqual([
      { 'url.template': '/nodes', 'modal.outcome': 'closed' },
      { 'url.template': '/nodes/:name', 'modal.outcome': 'success' },
    ]);
  });

  it('unregisters its sink once unmounted', async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={['/nodes']}>
        <RoutePatternProvider>
          <PageViewTracker logsUrl={LOGS_URL} />
        </RoutePatternProvider>
      </MemoryRouter>,
    );
    await waitFor(() => expect(sinkSlot().sink).not.toBeNull());

    unmount();

    expect(sinkSlot().sink).toBeNull();
  });

  it('receives events from a federated app bundling its own core-ui copy', async () => {
    render(
      <MemoryRouter initialEntries={['/nodes']}>
        <RoutePatternProvider>
          <PageViewTracker logsUrl={LOGS_URL} />
          <Routes>
            <Route path="/nodes" element={null} />
          </Routes>
        </RoutePatternProvider>
      </MemoryRouter>,
    );
    await waitFor(() => expect(sinkSlot().sink).not.toBeNull());

    jest.isolateModules(() => {
      const remoteCopy = jest.requireActual('@scality/core-ui/dist/telemetry');
      remoteCopy.emitUIEvent('ui.form_submit', { 'form.outcome': 'submitted' });
    });
    act(hidePage);

    await waitFor(() => expect(latestExporter().getFinishedLogRecords()).toHaveLength(2));
    const formSubmit = latestExporter()
      .getFinishedLogRecords()
      .find((record) => record.eventName === 'ui.form_submit');
    expect(formSubmit?.attributes).toEqual({ 'url.template': '/nodes', 'form.outcome': 'submitted' });
  });

  it('renders the page when the exporter cannot be created', () => {
    OTLPLogExporter.mockImplementationOnce(() => {
      throw new Error('invalid URL');
    });

    const { getByText } = render(
      <MemoryRouter initialEntries={['/nodes']}>
        <RoutePatternProvider>
          <PageViewTracker logsUrl={LOGS_URL} />
          <Routes>
            <Route path="/nodes" element={<p>nodes</p>} />
          </Routes>
        </RoutePatternProvider>
      </MemoryRouter>,
    );

    expect(getByText('nodes')).toBeTruthy();
  });
});
