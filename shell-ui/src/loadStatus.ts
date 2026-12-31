import type { QueryObserverResult } from '@tanstack/react-query';

export type LoadStatus = 'idle' | 'loading' | 'success' | 'error';

/**
 * TanStack Query v5 reports both "disabled, never fetched" and "first fetch in flight" as `pending`.
 * The statuses federated apps read from the shell keep the two apart, so `fetchStatus` tells them apart again.
 */
export const toLoadStatus = ({
  status,
  fetchStatus,
}: Pick<QueryObserverResult, 'status' | 'fetchStatus'>): LoadStatus => {
  if (status === 'pending') {
    return fetchStatus === 'idle' ? 'idle' : 'loading';
  }
  return status;
};
