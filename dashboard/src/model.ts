export const pageIds = ['overview', 'health', 'portfolio', 'strategies', 'trading'] as const;
export type PageId = (typeof pageIds)[number];
export type DataStatus = 'UNKNOWN' | 'UNAVAILABLE' | 'NOT_CONNECTED';

export function pageFromHash(hash: string): PageId {
  const candidate = hash.replace(/^#\/?/, '');
  return pageIds.find((page) => page === candidate) ?? 'overview';
}

// Configuration only: these symbols are not positions or market observations.
export const researchUniverse = [
  { symbol: 'SPY', type: 'etf' },
  { symbol: 'QQQ', type: 'etf' },
  { symbol: 'NVDA', type: 'equity' },
  { symbol: 'AMD', type: 'equity' },
  { symbol: 'MSFT', type: 'equity' },
] as const;

export const serviceStates = [
  { id: 'api', status: 'NOT_CONNECTED' },
  { id: 'market', status: 'NOT_CONNECTED' },
  { id: 'broker', status: 'NOT_CONNECTED' },
  { id: 'risk', status: 'UNKNOWN' },
] as const satisfies readonly { id: string; status: DataStatus }[];
