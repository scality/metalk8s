import React from 'react';
import { setupServer } from 'msw/node';
import { rest } from 'msw';
import { renderHook, waitFor } from '@testing-library/react';
import { useQuery } from '@tanstack/react-query';
import { getNodesCountQuery, getVolumesCountQuery } from './k8s';
import { afterAll, beforeAll, jest } from '@jest/globals';
import { TestQueryClientProvider } from '../../components/__TEST__/util';
const k8sUrl = 'https://10.0.0.1:8443/api/kubernetes';
const nodes = {
  kind: 'NodeList',
  apiVersion: 'v1',
  metadata: {
    selfLink: '/api/v1/nodes',
    resourceVersion: '8885971',
  },
  items: [{}],
};
const persistentvolumes = {
  kind: 'PersistentVolumeList',
  apiVersion: 'v1',
  metadata: {
    selfLink: '/api/v1/persistentvolumes',
    resourceVersion: '9186732',
  },
  items: [{}, {}, {}, {}, {}],
};
const token = () => Promise.resolve('eyxxxx');
const server = setupServer(
  rest.get(`${k8sUrl}/api/v1/nodes`, (req, res, ctx) => {
    return res(ctx.json(nodes));
  }),
  rest.get(`${k8sUrl}/api/v1/persistentvolumes`, (req, res, ctx) => {
    return res(ctx.json(persistentvolumes));
  }),
);
describe('getNodesCount', () => {
  jest.useFakeTimers();
  beforeAll(() =>
    server.listen({
      onUnhandledRequest: 'error',
    }),
  );
  afterEach(() => server.resetHandlers());

  const wrapper = TestQueryClientProvider;

  it('should return the number of nodes in the cluster', async () => {
    // S
    const { result } = renderHook(() => useQuery(getNodesCountQuery(k8sUrl, token)), {
      wrapper,
    });
    // E & V
    await waitFor(() => expect(result.current.data).toEqual(1));
  });
  it('should return the number of volumes in the cluster', async () => {
    // S
    const { result } = renderHook(() => useQuery(getVolumesCountQuery(k8sUrl, token)), {
      wrapper,
    });
    // E & V
    await waitFor(() => expect(result.current.data).toEqual(5));
  });
  afterAll(() => {
    server.close();
  });
});
