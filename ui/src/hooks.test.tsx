import { act, renderHook, waitFor } from '@testing-library/react';
import { onlineManager } from '@tanstack/react-query';
import { AllTheProviders } from './components/__TEST__/util';
import { useSymetricalChartSeries } from './hooks';

const resolvedQuery = (key: string) => ({
  queryKey: [key],
  queryFn: jest.fn(() => Promise.resolve({ key, data: { result: [] } })),
});

// Stable across renders, as the hook expects: it re-runs its series effect when this changes.
const noSeries = () => ({ above: [], below: [] });

describe('useSymetricalChartSeries', () => {
  it('keeps loading while one of its range queries is disabled', async () => {
    const above = resolvedQuery('above');
    const { result } = renderHook(
      () =>
        useSymetricalChartSeries({
          getAboveQueries: () => [above],
          getBelowQueries: () => [{ ...resolvedQuery('below'), enabled: false }],
          transformPrometheusDataToSeries: noSeries,
        }),
      { wrapper: AllTheProviders() },
    );

    await waitFor(() => expect(above.queryFn).toHaveBeenCalled());
    await act(() => above.queryFn.mock.results[0].value);

    expect(result.current.isLoading).toBe(true);
  });

  it('keeps loading while its range queries wait for the network', () => {
    onlineManager.setOnline(false);
    try {
      const { result } = renderHook(
        () =>
          useSymetricalChartSeries({
            getAboveQueries: () => [resolvedQuery('above')],
            getBelowQueries: () => [resolvedQuery('below')],
            transformPrometheusDataToSeries: noSeries,
          }),
        { wrapper: AllTheProviders() },
      );

      expect(result.current.isLoading).toBe(true);
    } finally {
      onlineManager.setOnline(true);
    }
  });

  it('stops loading once every range query has answered', async () => {
    const { result } = renderHook(
      () =>
        useSymetricalChartSeries({
          getAboveQueries: () => [resolvedQuery('above')],
          getBelowQueries: () => [resolvedQuery('below')],
          transformPrometheusDataToSeries: noSeries,
        }),
      { wrapper: AllTheProviders() },
    );

    await waitFor(() => expect(result.current.isLoading).toBe(false));
  });
});
