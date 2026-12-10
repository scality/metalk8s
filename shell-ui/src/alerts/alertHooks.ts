import { useContext } from 'react';
import { AlertContext } from './alertContext';
import type { FilterLabels, Alert } from './services/alertUtils';
import { getHealthStatus, filterAlerts } from './services/alertUtils';
import { type V3QueryResult, toV3QueryResult } from './v3QueryResult';
export const getPlatformAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['ClusterAtRisk', 'ClusterDegraded'],
  };
};
export const getNodesAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['NodeAtRisk', 'NodeDegraded'],
  };
};
export const getVolumesAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['VolumeAtRisk', 'VolumeDegraded'],
  };
};
export const getNetworksAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['NetworkDegraded'],
  };
};
export const getServicesAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['PlatformServicesAtRisk', 'PlatformServicesDegraded'],
  };
};
export const getK8SMasterAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['KubernetesControlPlaneAtRisk', 'KubernetesControlPlaneDegraded'],
  };
};
export const getBootstrapAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['BootstrapServicesDegraded'],
  };
};
export const getMonitoringAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['MonitoringServiceAtRisk', 'MonitoringServiceDegraded'],
  };
};
export const getAlertingAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['AlertingServiceAtRisk', 'AlertingServiceDegraded'],
  };
};
export const getLoggingAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['LoggingServiceDegraded'],
  };
};
export const getDashboardingAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['DashboardingServiceDegraded'],
  };
};
export const getIngressControllerAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['IngressControllerServicesDegraded'],
  };
};
export const getAuthenticationAlertSelectors = (): FilterLabels => {
  return {
    alertname: ['AuthenticationServiceDegraded'],
  };
};

/**
 *
 * @param {FilterLabels} filters
 * @returns An array of alerts with the highest severity
 */
export const useHighestSeverityAlerts = (filters: FilterLabels): Alert[] => {
  const query = useAlerts(filters);
  const filteredAlerts = query && query.alerts;
  if (!filteredAlerts || !filteredAlerts.length) return [];
  const health = getHealthStatus(filteredAlerts);
  return filteredAlerts.filter((alert) => alert.severity === health);
};

/**
 * Hook that enables retrieval of alerts fetched by <AlertProvider />
 *
 * @returns the alerts query result, in react-query 3 shape: `status` is 'idle' | 'loading' | 'success' | 'error'
 */
export function useAlerts(filters?: FilterLabels): Omit<V3QueryResult<Alert[]>, 'data'> & { alerts?: Alert[] } {
  const query = useContext(AlertContext);

  if (!query) {
    throw new Error('The useAlerts hook can only be used within AlertProvider.');
  }

  const result = toV3QueryResult(query);
  if (result.status === 'success') {
    const { data, ...rest } = result;
    return { ...rest, alerts: filterAlerts(data, filters) };
  }
  return result;
}
