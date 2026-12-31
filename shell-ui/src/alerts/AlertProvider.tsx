import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { useQueryClient as useV3QueryClient } from 'react-query';
import { Loader } from '@scality/core-ui/dist/components/loader/Loader.component';
import { useAuth } from '../auth/AuthProvider';
import { getAlerts } from './services/alertManager';
import { AlertContext } from './alertContext';

export const ALERTS_QUERY_KEY = ['activeAlerts'];

/**
 * A wrapper fetching alerts and ensuring their accuracy via a polling refresh strategy.
 *
 * @param string alert manager url
 * @param React.ReactNode children react node
 * @returns
 */

export default function AlertProvider({
  alertManagerUrl,
  children,
}: {
  alertManagerUrl: string;
  children: React.ReactNode;
}) {
  const { getToken } = useAuth();
  const v3QueryClient = useV3QueryClient();
  const query = useQuery({
    queryKey: ALERTS_QUERY_KEY,
    // Fetched through the react-query 3 client as well, so the MCP tools that read the alerts, their
    // error and dataUpdateCount from `context.queryClient` keep working. That v3 fetch owns the retries,
    // so its entry only turns to error once they are spent; and nothing observes it, so it never expires.
    // Remove once the tools read `context.queryClientV5` (MK8S-592).
    queryFn: () =>
      v3QueryClient.fetchQuery(ALERTS_QUERY_KEY, async () => getAlerts(alertManagerUrl, await getToken()), {
        cacheTime: Infinity,
        retry: 3,
      }),
    retry: false,
    refetchInterval: 30000,
    // TODO manage this refresh interval globally
    // avoid stucking at the hard loading state before alertmanager is ready
    initialData: [],
  });
  return (
    <AlertContext.Provider value={query}>
      {query.isPending && <Loader size="massive" centered={true} aria-label="loading" />}
      {!query.isPending && children}
    </AlertContext.Provider>
  );
}
