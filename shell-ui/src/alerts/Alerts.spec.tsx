import './index';
import packageJson from '../../package.json';
const { version } = packageJson;
import { render } from '@testing-library/react';
import { act, renderHook } from '@testing-library/react-hooks';
import { setupServer } from 'msw/node';
import { rest } from 'msw';
import { afterAll, beforeAll, jest } from '@jest/globals';
import AlertProvider from './AlertProvider';
import { useAlerts } from './alertHooks';
import { createTestQueryClients, TestQueryClientsProvider } from '../__TESTS__/queryClients';
import type { ReactNode } from 'react';
import { defaultScheduler, notifyManager } from '@tanstack/react-query';
const testService = 'http://10.0.0.1/api/alertmanager';
const alerts = [
  {
    annotations: {
      description: 'Cluster has overcommitted CPU resource requests for Pods and cannot tolerate node failure.',
      runbook_url:
        'https://github.com/kubernetes-monitoring/kubernetes-mixin/tree/master/runbook.md#alert-name-kubecpuovercommit',
      summary: 'Cluster has overcommitted CPU resource requests.',
    },
    endsAt: new Date(new Date().getTime() + 1000 * 60 * 60 * 24).toISOString(),
    fingerprint: '4b079d5d0a61b096',
    receivers: [
      {
        name: 'null',
      },
    ],
    startsAt: '2021-04-06T12:59:02.940Z',
    status: {
      inhibitedBy: [],
      silencedBy: [],
      state: 'active',
    },
    updatedAt: '2021-04-08T16:24:32.943Z',
    generatorURL:
      'http://prometheus-operator-prometheus.metalk8s-monitoring:9090/graph?g0.expr=sum%28namespace%3Akube_pod_container_resource_requests_cpu_cores%3Asum%29+%2F+sum%28kube_node_status_allocatable_cpu_cores%29+%3E+%28count%28kube_node_status_allocatable_cpu_cores%29+-+1%29+%2F+count%28kube_node_status_allocatable_cpu_cores%29\u0026g0.tab=1',
    labels: {
      alertname: 'KubeCPUOvercommit',
      prometheus: 'metalk8s-monitoring/prometheus-operator-prometheus',
      severity: 'warning',
    },
  },
  {
    annotations: {
      description: 'Cluster has overcommitted memory resource requests for Pods and cannot tolerate node failure.',
      runbook_url:
        'https://github.com/kubernetes-monitoring/kubernetes-mixin/tree/master/runbook.md#alert-name-kubememoryovercommit',
      summary: 'Cluster has overcommitted memory resource requests.',
    },
    endsAt: new Date(new Date().getTime() + 1000 * 60 * 60 * 24).toISOString(),
    fingerprint: 'b038f46991b016ab',
    receivers: [
      {
        name: 'null',
      },
    ],
    startsAt: '2021-04-06T12:59:02.940Z',
    status: {
      inhibitedBy: [],
      silencedBy: [],
      state: 'active',
    },
    updatedAt: '2021-04-08T16:24:32.944Z',
    generatorURL:
      'http://prometheus-operator-prometheus.metalk8s-monitoring:9090/graph?g0.expr=sum%28namespace%3Akube_pod_container_resource_requests_memory_bytes%3Asum%29+%2F+sum%28kube_node_status_allocatable_memory_bytes%29+%3E+%28count%28kube_node_status_allocatable_memory_bytes%29+-+1%29+%2F+count%28kube_node_status_allocatable_memory_bytes%29\u0026g0.tab=1',
    labels: {
      alertname: 'KubeMemoryOvercommit',
      prometheus: 'metalk8s-monitoring/prometheus-operator-prometheus',
      severity: 'warning',
    },
  },
  {
    annotations: {
      message:
        'This is an alert meant to ensure that the entire alerting pipeline is functional.\nThis alert is always firing, therefore it should always be firing in Alertmanager\nand always fire against a receiver. There are integrations with various notification\nmechanisms that send a notification when this alert is not firing. For example the\n"DeadMansSnitch" integration in PagerDuty.',
    },
    endsAt: new Date(new Date().getTime() + 1000 * 60 * 60 * 24).toISOString(),
    fingerprint: 'fc30b79dbdb0a043',
    receivers: [
      {
        name: 'null',
      },
    ],
    startsAt: '2021-04-06T12:53:25.520Z',
    status: {
      inhibitedBy: [],
      silencedBy: [],
      state: 'active',
    },
    updatedAt: '2021-04-08T16:23:25.522Z',
    generatorURL:
      'http://prometheus-operator-prometheus.metalk8s-monitoring:9090/graph?g0.expr=vector%281%29\u0026g0.tab=1',
    labels: {
      alertname: 'Watchdog',
      prometheus: 'metalk8s-monitoring/prometheus-operator-prometheus',
      severity: 'none',
    },
  },
];
const server = setupServer(
  rest.get(`${testService}/api/v2/alerts`, (req, res, ctx) => {
    return res(ctx.json(alerts));
  }),
);
describe('alerts', () => {
  beforeAll(() =>
    server.listen({
      onUnhandledRequest: 'error',
    }),
  );
  afterEach(() => server.resetHandlers());
  it('should export a renderable AlertProvider', () => {
    //E
    const { queryByText } = render(
      <TestQueryClientsProvider>
        <AlertProvider alertManagerUrl={testService}>test</AlertProvider>
      </TestQueryClientsProvider>,
    );
    //V
    expect(queryByText('test')).toBeInTheDocument();
  });
  const renderUseAlerts = (clients = createTestQueryClients()) =>
    renderHook(() => useAlerts(), {
      wrapper: ({ children }: { children: ReactNode }) => (
        <TestQueryClientsProvider clients={clients}>
          <AlertProvider alertManagerUrl={testService}>{children}</AlertProvider>
        </TestQueryClientsProvider>
      ),
    });

  it('should retrieve expected alert', async () => {
    //E
    const { result, waitForNextUpdate } = renderUseAlerts();
    await waitForNextUpdate();
    //V
    expect(result.current.alerts.map((alert) => alert.originalAlert)).toStrictEqual(alerts);
  });

  it('keeps the react-query 3 status fields that federated apps read', async () => {
    const { result, waitForNextUpdate } = renderUseAlerts();
    await waitForNextUpdate();

    expect(result.current).toMatchObject({
      status: 'success',
      isSuccess: true,
      isLoading: false,
      isIdle: false,
    });
    expect(result.current).not.toHaveProperty('isPending');
    expect(result.current).not.toHaveProperty('data');
  });

  it('leaves the alerts readable from the react-query 3 client the MCP tools receive', async () => {
    const clients = createTestQueryClients();
    const { waitForNextUpdate } = renderUseAlerts(clients);
    await waitForNextUpdate();

    const state = clients.queryClient.getQueryState<{ originalAlert: unknown }[]>(['activeAlerts']);
    expect(state?.dataUpdateCount).toBeGreaterThan(0);
    expect(state?.data?.map((alert) => alert.originalAlert)).toStrictEqual(alerts);
  });

  // The retry back-off (1 s, 2 s, 4 s) and the 5-minute garbage collection run on a fake clock.
  describe('on a fake clock', () => {
    beforeEach(() => {
      jest.useFakeTimers({ doNotFake: ['queueMicrotask'] });
      notifyManager.setScheduler(queueMicrotask);
    });
    afterEach(() => {
      notifyManager.setScheduler(defaultScheduler);
      jest.useRealTimers();
    });

    const advanceUntil = async (done: () => boolean) => {
      for (let i = 0; i < 1000 && !done(); i++) {
        await act(async () => {
          await jest.advanceTimersByTimeAsync(10);
        });
      }
      expect(done()).toBe(true);
    };

    const failWith = (status: number) => {
      const calls = { count: 0 };
      server.use(
        rest.get(`${testService}/api/v2/alerts`, (req, res, ctx) => {
          calls.count += 1;
          return res(ctx.status(status));
        }),
      );
      return calls;
    };

    it('reports a failed fetch as an error, keeping the initial empty alert list', async () => {
      failWith(500);

      const { result } = renderUseAlerts();

      await advanceUntil(() => result.current.status === 'error');
      expect(result.current).toMatchObject({ isError: true, isLoading: false, isIdle: false });
      expect((result.current as { data?: unknown }).data).toEqual([]);
    });

    it('leaves the Alertmanager error readable from the react-query 3 client, after 3 retries', async () => {
      const calls = failWith(403);
      const clients = createTestQueryClients();

      const { result } = renderUseAlerts(clients);
      await advanceUntil(() => result.current.status === 'error');

      const state = clients.queryClient.getQueryState(['activeAlerts']);
      expect(state?.status).toBe('error');
      expect((state?.error as Error).message).toBe('Alert manager responded with 403');
      expect(calls.count).toBe(4);
    });

    it('retries a transient Alertmanager failure without ever putting either cache in error', async () => {
      let calls = 0;
      server.use(
        rest.get(`${testService}/api/v2/alerts`, (req, res, ctx) => {
          calls += 1;
          return calls === 1 ? res(ctx.status(503)) : res(ctx.json(alerts));
        }),
      );
      const clients = createTestQueryClients();
      const v3Statuses: string[] = [];
      clients.queryClient.getQueryCache().subscribe(() => {
        const status = clients.queryClient.getQueryState(['activeAlerts'])?.status;
        if (status) v3Statuses.push(status);
      });

      const { result } = renderUseAlerts(clients);
      await advanceUntil(
        () => clients.queryClient.getQueryState(['activeAlerts'])?.status === 'success' && result.current.isSuccess,
      );

      expect(calls).toBe(2);
      expect(v3Statuses).not.toContain('error');
      expect(result.current.isError).toBe(false);
    });

    it('keeps the alerts in the react-query 3 cache past its 5-minute garbage collection, with no observer', async () => {
      const clients = createTestQueryClients();
      const { unmount } = renderUseAlerts(clients);
      await advanceUntil(() => !!clients.queryClient.getQueryState(['activeAlerts'])?.dataUpdateCount);
      unmount();

      jest.advanceTimersByTime(10 * 60 * 1000);

      expect(clients.queryClient.getQueryState(['activeAlerts'])?.dataUpdateCount).toBe(1);
    });
  });
  afterAll(() => server.close());
});
