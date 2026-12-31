import type { useQuery } from '@tanstack/react-query';
export const getNodesCountQuery = (k8sUrl: string, token?: string | null): typeof useQuery => {
  return {
    // @ts-expect-error - FIXME when you are working on it
    queryKey: ['countNodes'],
    queryFn: () =>
      fetch(`${k8sUrl}/api/v1/nodes`, {
        headers: {
          authorization: `bearer ${token}`,
        },
      })
        .then((r) => {
          if (r.ok) {
            return r.json();
          }
        })
        .then((res) => {
          return res.items.length;
        }),
    refetchInterval: 10000,
    enabled: token ? true : false,
  };
};
export const getVolumesCountQuery = (k8sUrl: string, token?: string | null): typeof useQuery => {
  return {
    // @ts-expect-error - FIXME when you are working on it
    queryKey: ['countVolumes'],
    queryFn: () =>
      fetch(`${k8sUrl}/api/v1/persistentvolumes`, {
        headers: {
          authorization: `bearer ${token}`,
        },
      })
        .then((r) => {
          if (r.ok) {
            return r.json();
          }
        })
        .then((res) => {
          return res.items.length;
        }),
    refetchInterval: 10000,
    enabled: token ? true : false,
  };
};
