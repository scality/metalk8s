/**
 * A disabled query that has never run, which the symmetrical charts and the quantile tooltip keep
 * showing as loading.
 * react-query 3 reports it as its own `idle` status; TanStack Query v5 folds it into `pending`.
 */
export const isQueryIdle = (query: { status: string }) => query.status === 'idle';
