import { chartColors } from '@scality/core-ui/dist/style/theme';

export const REFRESH_TIMEOUT = 15000;
export const REFRESH_METRICS_GRAPH = 60000;
export const FR_LANG = 'FR';
export const EN_LANG = 'EN';
export const LANGUAGE = 'language';
/**
 * The alert that fires permanently to prove the alerting pipeline works (`expr: vector(1)`,
 * severity none). Its ABSENCE is the signal: the navbar raises "Alerting Service is Unavailable"
 * on it, and getAlerts reports it to the assistant, so both have to mean the same alert.
 */
export const WATCHDOG_ALERT_NAME = 'Watchdog';

export const STATUS_WARNING = 'warning';
export const STATUS_CRITICAL = 'critical';
export const STATUS_SUCCESS = 'success';
export const STATUS_NONE = 'none';
export const STATUS_HEALTH = 'healthy';
export const API_STATUS_READY = 'ready';
export const API_STATUS_NOT_READY = 'not_ready';
export const API_STATUS_UNKNOWN = 'unknown';
export const API_STATUS_DEPLOYING = 'deploying';
export const STATUS_BOUND = 'Bound';
export const STATUS_PENDING = 'Pending';
export const STATUS_TERMINATING = 'Terminating';
export const STATUS_FAILED = 'Failed';
export const STATUS_AVAILABLE = 'Available';
export const STATUS_RELEASED = 'Released';
export const STATUS_UNKNOWN = 'Unknown';
export const STATUS_READY = 'Ready';
export const STATUS_RUNNING = 'Running';
export const STATUS_SUCCEEDED = 'Succeeded';
export const SPARSE_LOOP_DEVICE = 'sparseLoopDevice';
export const RAW_BLOCK_DEVICE = 'rawBlockDevice';
export const LVM_LOGICAL_VOLUME = 'LVMLogicalVolume';
export const VOLUME_CONDITION_EXCLAMATION = 'exclamation';
export const VOLUME_CONDITION_UNLINK = 'unlink';
export const VOLUME_CONDITION_LINK = 'link';
// metrics chart
export const LAST_SEVEN_DAYS = 'Last 7 days';
export const LAST_TWENTY_FOUR_HOURS = 'Last 24 hours';
export const LAST_ONE_HOUR = 'Last 1 hour';
export const SAMPLE_DURATION_LAST_SEVEN_DAYS = 7 * 24 * 60 * 60;
export const SAMPLE_DURATION_LAST_TWENTY_FOUR_HOURS = 24 * 60 * 60;
export const SAMPLE_DURATION_LAST_ONE_HOUR = 60 * 60;
export const SAMPLE_FREQUENCY_LAST_SEVEN_DAYS = 60 * 60;
export const SAMPLE_FREQUENCY_LAST_TWENTY_FOUR_HOURS = 720;
export const SAMPLE_FREQUENCY_LAST_ONE_HOUR = 30;
export const QUERY_LAST_SEVEN_DAYS = 'now-7d';
export const QUERY_LAST_TWENTY_FOUR_HOURS = 'now-24h';
export const QUERY_LAST_ONE_HOUR = 'now-1h';
export const PORT_NODE_EXPORTER = '9100';
// alert
export const NODE_FILESYSTEM_SPACE_FILLINGUP = 'NodeFilesystemSpaceFillingUp';
export const NODE_FILESYSTEM_ALMOST_OUTOF_SPACE = 'NodeFilesystemAlmostOutOfSpace';
export const NODE_FILESYSTEM_FILES_FILLINGUP = 'NodeFilesystemFilesFillingUp';
export const NODE_FILESYSTEM_ALMOST_OUTOF_FILES = 'NodeFilesystemAlmostOutOfFiles';
const NODE_NETWORK_RECEIVE_ERRS = 'NodeNetworkReceiveErrs';
const NODE_NETWORK_TRANSMIT_ERRS = 'NodeNetworkTransmitErrs';
const NODE_HIGHNUMBER_CONNTRACKENTRIES_USED = 'NodeHighNumberConntrackEntriesUsed';
const NODE_CLOCK_SKEW_DETECTED = 'NodeClockSkewDetected';
const NODE_CLOCK_NOT_SYNCHRONISING = 'NodeClockNotSynchronising';
const NODE_NETWORK_INTERFACE_FLAPPING = 'NodeNetworkInterfaceFlapping';
const NODE_BONDING_DEGRADED = 'NodeBondingDegraded';
const NODE_BONDING_PORT_MISSING = 'NodeBondingPortMissing';
const KUBE_NODE_NOT_READY = 'KubeNodeNotReady';
const KUBE_NODE_UNREACHABLE = 'KubeNodeUnreachable';
const KUBELET_TOOMANY_PODS = 'KubeletTooManyPods';
const KUBE_NODE_READINESS_FLAPPING = 'KubeNodeReadinessFlapping';
const KUBELET_PLEG_DURATION_HIGH = 'KubeletPlegDurationHigh';
const KUBELET_POD_STARTUP_LATENCY_HIGH = 'KubeletPodStartUpLatencyHigh';
export const NODE_ALERTS_GROUP = [
  NODE_FILESYSTEM_SPACE_FILLINGUP,
  NODE_FILESYSTEM_ALMOST_OUTOF_SPACE,
  NODE_FILESYSTEM_FILES_FILLINGUP,
  NODE_FILESYSTEM_ALMOST_OUTOF_FILES,
  NODE_NETWORK_RECEIVE_ERRS,
  NODE_NETWORK_TRANSMIT_ERRS,
  NODE_HIGHNUMBER_CONNTRACKENTRIES_USED,
  NODE_CLOCK_SKEW_DETECTED,
  NODE_CLOCK_NOT_SYNCHRONISING,
  NODE_NETWORK_INTERFACE_FLAPPING,
  NODE_BONDING_DEGRADED,
  NODE_BONDING_PORT_MISSING,
  KUBE_NODE_NOT_READY,
  KUBE_NODE_UNREACHABLE,
  KUBELET_TOOMANY_PODS,
  KUBE_NODE_READINESS_FLAPPING,
  KUBELET_PLEG_DURATION_HIGH,
  KUBELET_POD_STARTUP_LATENCY_HIGH,
];
// The size of the status circle
export const CIRCLE_BASE_SIZE = 'CIRCLE_BASE_SIZE';
export const CIRCLE_DOUBLE_SIZE = 'CIRCLE_DOUBLE_SIZE';
// LineChart colors
export const lineColor1 = chartColors.lineColor1;
export const lineColor2 = chartColors.lineColor2;
export const lineColor3 = chartColors.lineColor3;
export const lineColor4 = chartColors.lineColor4;
export const lineColor5 = chartColors.lineColor5;
export const lineColor6 = chartColors.lineColor6;
export const lineColor7 = chartColors.lineColor7;
export const lineColor8 = chartColors.lineColor8;
// Grafana dashboard UIDs (for stable links)
export const GRAFANA_DASHBOARDS = {
  logs: 'a7e130cb82be229d6f3edbfd0a438001',
  nodes: 'node-exporter-full',
  volumes: '919b92a8e8041bd567af9edab12c840c',
};
// Height of the charts
export const HEIGHT_DEFAULT_CHART = 160;
export const HEIGHT_SYMMETRICAL_CHART = 160;
export const NODES_LIMIT_QUANTILE = 8;
export const NODE_SYNC_ID = 'nodeMetrics';
export const DASHBOARD_SYNC_ID = 'dashboard';
export const DASHBOARD_QUANTILE_SYNC_ID = 'dashboard-quantile';

// Chart color values for consistent coloring across components
export const CHART_COLOR_VALUES = Object.values(chartColors);
export const UNIT_RANGE_BS = [
  {
    threshold: 1,
    label: 'B/s',
  },
  {
    threshold: 1024,
    label: 'KiB/s',
  },
  {
    threshold: 1024 * 1024,
    label: 'MiB/s',
  },
  {
    threshold: 1024 * 1024 * 1024,
    label: 'GiB/s',
  },
  {
    threshold: 1024 * 1024 * 1024 * 1024,
    label: 'TiB/s',
  },
];

export const UNIT_RANGE_SECONDS = [
  {
    threshold: 1,
    label: 'µs',
  },
  {
    threshold: 1000,
    label: 'ms',
  },
  {
    threshold: 1000 * 1000,
    label: 's',
  },
  {
    threshold: 60 * 1000 * 1000,
    label: 'm',
  },
];
export const YAXIS_TITLE_READ_WRITE = 'write(+) / read(-)';
export const YAXIS_TITLE_IN_OUT = 'in(+) / out(-)';
export const CLUSTER_AVERAGE = 'Cluster Avg.';
