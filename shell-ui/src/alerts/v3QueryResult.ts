import type { UseQueryResult } from '@tanstack/react-query';
import { type LoadStatus, toLoadStatus } from '../loadStatus';

export type V3QueryResult<TData, TError = unknown> = Omit<
  UseQueryResult<TData, TError>,
  'status' | 'isLoading' | 'isPending'
> & {
  status: LoadStatus;
  isLoading: boolean;
  isIdle: boolean;
};

/**
 * Gives a v5 query result the react-query 3 status fields that federated apps read from `useAlerts`.
 * Remove once every app consuming `useAlerts` reads v5 statuses (MK8S-592).
 */
export const toV3QueryResult = <TData, TError>(result: UseQueryResult<TData, TError>): V3QueryResult<TData, TError> => {
  const { isPending: _isPending, ...rest } = result;
  const status = toLoadStatus(result);
  return { ...rest, status, isLoading: status === 'loading', isIdle: status === 'idle' };
};
