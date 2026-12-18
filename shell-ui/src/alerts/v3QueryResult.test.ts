import type { UseQueryResult } from '@tanstack/react-query';
import { toV3QueryResult } from './v3QueryResult';

const v5Result = (fields: Partial<UseQueryResult<string[]>>) =>
  ({ data: undefined, isPending: false, isLoading: false, ...fields }) as UseQueryResult<string[]>;

describe('toV3QueryResult', () => {
  it('reports a first fetch in flight as loading', () => {
    const result = toV3QueryResult(
      v5Result({ status: 'pending', fetchStatus: 'fetching', isPending: true, isLoading: true }),
    );

    expect(result).toMatchObject({ status: 'loading', isLoading: true, isIdle: false });
  });

  it('reports a disabled query that never fetched as idle, not loading', () => {
    const result = toV3QueryResult(v5Result({ status: 'pending', fetchStatus: 'idle', isPending: true }));

    expect(result).toMatchObject({ status: 'idle', isLoading: false, isIdle: true });
  });

  it('reports a background refetch of loaded data as success, not loading', () => {
    const result = toV3QueryResult(
      v5Result({ status: 'success', fetchStatus: 'fetching', data: ['alert'], isFetching: true }),
    );

    expect(result).toMatchObject({ status: 'success', isLoading: false, isIdle: false, data: ['alert'] });
  });

  it('drops isPending, which react-query 3 results never had', () => {
    const result = toV3QueryResult(v5Result({ status: 'error', fetchStatus: 'idle' }));

    expect(result).toMatchObject({ status: 'error', isLoading: false, isIdle: false });
    expect(result).not.toHaveProperty('isPending');
  });
});
