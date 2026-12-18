import { toLoadStatus } from './loadStatus';

describe('toLoadStatus', () => {
  it('reports a first fetch in flight as loading', () => {
    expect(toLoadStatus({ status: 'pending', fetchStatus: 'fetching' })).toBe('loading');
  });

  it('reports a disabled query that never fetched as idle', () => {
    expect(toLoadStatus({ status: 'pending', fetchStatus: 'idle' })).toBe('idle');
  });

  it('keeps settled statuses unchanged', () => {
    expect(toLoadStatus({ status: 'success', fetchStatus: 'fetching' })).toBe('success');
    expect(toLoadStatus({ status: 'error', fetchStatus: 'idle' })).toBe('error');
  });
});
