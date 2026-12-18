import {
  QueryClient as TanstackQueryClient,
  QueryClientProvider as TanstackQueryClientProvider,
} from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { QueryClientProvider as BaseQueryClientProvider, QueryClient } from 'react-query';

export const QueryClientProvider = BaseQueryClientProvider as React.ComponentType<{
  client: QueryClient;
  contextSharing?: boolean;
  children?: React.ReactNode;
}>;

export const queryClient = new QueryClient();

/** Separate cache from `queryClient`: v3 and v5 hooks never see each other's queries. */
export const queryClientV5 = new TanstackQueryClient();

/**
 * v5 dropped `contextSharing`: federated apps reach the v5 client only if
 * `@tanstack/react-query` is a shared singleton (see rspack.config.ts).
 */
export const ShellQueryClientProviders = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={queryClient} contextSharing={true}>
    <TanstackQueryClientProvider client={queryClientV5}>{children}</TanstackQueryClientProvider>
  </QueryClientProvider>
);
