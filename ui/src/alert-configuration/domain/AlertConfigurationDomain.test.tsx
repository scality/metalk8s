import { renderHook, waitFor } from '@testing-library/react';
import { onlineManager } from '@tanstack/react-query';
import { TestQueryClientProvider } from '../../components/__TEST__/util';
import { type IAlertConfigurationStore, useAlertConfiguration } from './AlertConfigurationDomain';

const store = {
  getAlertConfiguration: jest.fn(() => Promise.resolve({ host: 'smtp.example.com' })),
  getAlertStoreLogs: jest.fn(() => Promise.resolve([])),
} as unknown as IAlertConfigurationStore;

describe('useAlertConfiguration', () => {
  afterEach(() => onlineManager.setOnline(true));

  it('reports the configuration as loading while offline, until it can be fetched', async () => {
    onlineManager.setOnline(false);
    const { result } = renderHook(() => useAlertConfiguration({ alertConfigurationStore: store }), {
      wrapper: TestQueryClientProvider,
    });

    expect(result.current.alertConfiguration.status).toBe('loading');

    onlineManager.setOnline(true);
    await waitFor(() => expect(result.current.alertConfiguration.status).toBe('success'));
  });
});
