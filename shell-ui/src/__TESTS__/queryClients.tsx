import {
  QueryClient as TanstackQueryClient,
  QueryClientProvider as TanstackQueryClientProvider,
} from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { QueryClient } from 'react-query';
import { QueryClientProvider } from '../QueryClientProvider';

/** Both clients the shell provides, without retries so a failing request settles at once. */
export const createTestQueryClients = () => ({
  queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  queryClientV5: new TanstackQueryClient({ defaultOptions: { queries: { retry: false } } }),
});

export type TestQueryClients = ReturnType<typeof createTestQueryClients>;

export const TestQueryClientsProvider = ({
  clients = createTestQueryClients(),
  children,
}: {
  clients?: TestQueryClients;
  children: ReactNode;
}) => (
  <QueryClientProvider client={clients.queryClient}>
    <TanstackQueryClientProvider client={clients.queryClientV5}>{children}</TanstackQueryClientProvider>
  </QueryClientProvider>
);
