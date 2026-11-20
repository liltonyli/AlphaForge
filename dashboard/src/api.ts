// The only reviewed network primitive. No arbitrary URL, method, body, or credentials.
export const apiPaths = ['/api/v1/dashboard', '/api/v1/research/runs', '/api/v1/health'] as const;
export type Availability = 'AVAILABLE' | 'LIMITED' | 'UNAVAILABLE' | 'ERROR';
export type Freshness = 'UNKNOWN' | 'RECENT' | 'STALE';
export interface Position { symbol: string; currency: 'USD'; quantity: string; average_cost: string }
export interface AccountData { currency: 'USD'; values: Record<'NetLiquidation' | 'TotalCashValue' | 'BuyingPower' | 'AvailableFunds', string | null>; positions: Position[]; pnl: null }
export interface QuoteData { symbol: 'SPY'; currency: 'USD'; bid: string; ask: string; bid_received_at: string; ask_received_at: string; finished_at: string; exchange_timestamp: null; market_data_type: null; contract_verified: false }
export interface Evidence<T> { availability: Availability; source_status: string | null; observed_at: string | null; exported_at: string | null; read_at: string; trust: string | null; freshness: Freshness; reason_codes: string[]; data: T | null }
export interface Dashboard { schema_version: 1; read_at: string; execution_available: false; broker_connection: 'UNKNOWN'; account: Evidence<AccountData>; quote: Evidence<QuoteData> }
export interface ResearchRun { run_id: string; generated_at: string; strategy: string; illustrative: boolean; metrics: Record<'total_return' | 'maximum_drawdown' | 'annualized_return', string | null>; freshness: 'STALE'; reason_codes: string[]; verification: 'COMPLETE_INVENTORY_SHA256' }
export interface Research { schema_version: 1; read_at: string; runs: ResearchRun[]; availability: Availability; reason_codes: string[] }
export interface Health { schema_version: 1; read_at: string; service: 'READ_ONLY'; broker_connection: 'UNKNOWN'; execution_available: false; account: { availability: Availability; freshness: Freshness }; quote: { availability: Availability; freshness: Freshness }; research: Availability }
export interface Bundle { dashboard: Dashboard; research: Research; health: Health }
const statuses = ['AVAILABLE', 'LIMITED', 'UNAVAILABLE', 'ERROR'];
const freshness = ['UNKNOWN', 'RECENT', 'STALE'];
const symbols = ['SPY', 'QQQ', 'NVDA', 'AMD', 'MSFT'];
const accountReasons = ['SOURCE_UNAUTHENTICATED', 'OBSERVATION_TIME_NOT_PUBLISHED'];
const quoteReasons = ['SOURCE_UNAUTHENTICATED', 'CONTRACT_AND_TYPE_NOT_PUBLISHED', 'ONE_SHOT_ONLY'];
const reasons = [...accountReasons, ...quoteReasons, 'NO_SOURCE_CONFIGURED', 'NO_DATA', 'INVALID_SNAPSHOT', 'OBSERVATION_EXPIRED', 'HISTORICAL_RESEARCH', 'INVALID_PUBLICATION'];
function check(value: unknown): asserts value { if (!value) throw new Error('INVALID_RESPONSE'); }
function object(value: unknown, fields: string[]): Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value));
  const record = value as Record<string, unknown>;
  check(Object.keys(record).sort().join(',') === [...fields].sort().join(','));
  return record;
}
function time(value: unknown): asserts value is string {
  check(typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value) && Number.isFinite(Date.parse(value)) && Date.parse(value) <= Date.now() && Date.parse(value) >= Date.parse('2000-01-01T00:00:00Z'));
}
function decimal(value: unknown): asserts value is string {
  check(typeof value === 'string' && value.length <= 128 && /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?$/.test(value));
  check(compareDecimals(value, '1e100') < 0 && compareDecimals(value, '-1e100') > 0);
}
function reasonList(value: unknown): asserts value is string[] { check(Array.isArray(value) && value.length <= 8 && value.every((r) => typeof r === 'string' && reasons.includes(r))); }
function base(record: Record<string, unknown>) { check(record.schema_version === 1); time(record.read_at); }
function evidence(value: unknown, kind: 'account' | 'quote') {
  const item = object(value, ['availability', 'source_status', 'observed_at', 'exported_at', 'read_at', 'trust', 'freshness', 'reason_codes', 'data']);
  check(statuses.includes(String(item.availability)) && freshness.includes(String(item.freshness))); time(item.read_at); reasonList(item.reason_codes);
  if (item.exported_at !== null) { time(item.exported_at); check(Date.parse(item.exported_at) <= Date.parse(item.read_at)); }
  if (item.data === null) {
    check(['UNAVAILABLE', 'ERROR'].includes(String(item.availability)) && item.source_status === null && item.observed_at === null && item.trust === null && item.freshness === 'UNKNOWN');
    return;
  }
  check(item.availability === 'LIMITED' && item.trust === 'OWNER_SELECTED_UNAUTHENTICATED_RESULT' && item.exported_at !== null);
  const expectedReasons = kind === 'account' ? accountReasons : quoteReasons;
  check(JSON.stringify(item.reason_codes) === JSON.stringify([...expectedReasons, ...(item.freshness === 'STALE' ? ['OBSERVATION_EXPIRED'] : [])]));
  if (kind === 'account') {
    check(item.source_status === 'OBSERVED' && item.observed_at === null && item.freshness === 'UNKNOWN');
    const data = object(item.data, ['currency', 'values', 'positions', 'pnl']); check(data.currency === 'USD' && data.pnl === null);
    const values = object(data.values, ['NetLiquidation', 'TotalCashValue', 'BuyingPower', 'AvailableFunds']);
    check(values.NetLiquidation !== null); Object.values(values).forEach((v) => { if (v !== null) decimal(v); });
    check(Array.isArray(data.positions) && data.positions.length <= 5);
    const seen = new Set();
    data.positions.forEach((p) => { const pos = object(p, ['symbol', 'currency', 'quantity', 'average_cost']); check(symbols.includes(String(pos.symbol)) && !seen.has(pos.symbol) && pos.currency === 'USD'); seen.add(pos.symbol); decimal(pos.quantity); decimal(pos.average_cost); check(compareDecimals(pos.average_cost, '0') >= 0); });
  } else {
    check(item.source_status === 'LIVE_QUOTE_OBSERVED'); time(item.observed_at);
    const data = object(item.data, ['symbol', 'currency', 'bid', 'ask', 'bid_received_at', 'ask_received_at', 'finished_at', 'exchange_timestamp', 'market_data_type', 'contract_verified']);
    check(data.symbol === 'SPY' && data.currency === 'USD' && data.exchange_timestamp === null && data.market_data_type === null && data.contract_verified === false);
    decimal(data.bid); decimal(data.ask); check(compareDecimals(data.bid, '0') > 0 && compareDecimals(data.ask, '0') > 0 && compareDecimals(data.bid, data.ask) <= 0);
    time(data.bid_received_at); time(data.ask_received_at); time(data.finished_at);
    const earliest = Math.min(Date.parse(data.bid_received_at), Date.parse(data.ask_received_at));
    check(Date.parse(item.observed_at) === earliest && Date.parse(data.finished_at) >= Math.max(Date.parse(data.bid_received_at), Date.parse(data.ask_received_at)) && Date.parse(data.finished_at) - earliest <= 120000 && Date.parse(data.finished_at) <= Date.parse(String(item.exported_at)));
    check(item.freshness === (Date.parse(item.read_at) - earliest <= 30000 ? 'RECENT' : 'STALE'));
  }
}
// Exact comparison for positive Decimal strings; display never converts money to Number.
function compareDecimals(a: string, b: string): number {
  const parts = (text: string): [bigint, number] => { const [coefficient, exponent = '0'] = text.toLowerCase().split('e'); const [whole, fraction = ''] = coefficient.split('.'); return [BigInt(whole + fraction), Number(exponent) - fraction.length]; };
  const [x, ex] = parts(a); const [y, ey] = parts(b); const shift = Math.min(ex, ey);
  const left = x * 10n ** BigInt(ex - shift); const right = y * 10n ** BigInt(ey - shift);
  return left < right ? -1 : left > right ? 1 : 0;
}
export function validateDashboard(value: unknown): Dashboard {
  const r = object(value, ['schema_version', 'read_at', 'execution_available', 'broker_connection', 'account', 'quote']); base(r); check(r.execution_available === false && r.broker_connection === 'UNKNOWN'); evidence(r.account, 'account'); evidence(r.quote, 'quote');
  check((r.account as Evidence<unknown>).read_at === r.read_at && (r.quote as Evidence<unknown>).read_at === r.read_at);
  return value as Dashboard;
}
export function validateResearch(value: unknown): Research {
  const r = object(value, ['schema_version', 'read_at', 'runs', 'availability', 'reason_codes']); base(r); reasonList(r.reason_codes); check(['AVAILABLE', 'UNAVAILABLE', 'ERROR'].includes(String(r.availability)) && Array.isArray(r.runs) && r.runs.length <= 8);
  check(r.availability === 'AVAILABLE' ? r.runs.length > 0 : r.runs.length === 0);
  const ids = new Set();
  r.runs.forEach((value) => { const run = object(value, ['run_id', 'generated_at', 'strategy', 'illustrative', 'metrics', 'freshness', 'reason_codes', 'verification']); check(typeof run.run_id === 'string' && /^[a-f0-9]{32}$/.test(run.run_id) && !ids.has(run.run_id)); ids.add(run.run_id); time(run.generated_at); check(Date.parse(run.generated_at) <= Date.parse(String(r.read_at))); check(['moving_average_trend', 'breakout_momentum', 'rsi_mean_reversion', 'zscore_mean_reversion'].includes(String(run.strategy)) && typeof run.illustrative === 'boolean' && run.freshness === 'STALE' && run.verification === 'COMPLETE_INVENTORY_SHA256'); check(JSON.stringify(run.reason_codes) === '["HISTORICAL_RESEARCH"]'); const metrics = object(run.metrics, ['total_return', 'maximum_drawdown', 'annualized_return']); Object.values(metrics).forEach((v) => { if (v !== null) decimal(v); }); });
  return value as Research;
}
export function validateHealth(value: unknown): Health {
  const r = object(value, ['schema_version', 'read_at', 'service', 'broker_connection', 'execution_available', 'account', 'quote', 'research']); base(r); check(r.service === 'READ_ONLY' && r.broker_connection === 'UNKNOWN' && r.execution_available === false && statuses.includes(String(r.research)));
  for (const kind of ['account', 'quote']) { const state = object(r[kind], ['availability', 'freshness']); check(statuses.includes(String(state.availability)) && freshness.includes(String(state.freshness))); }
  return value as Health;
}
export async function readApi(path: typeof apiPaths[number], signal: AbortSignal): Promise<unknown> {
  check(apiPaths.includes(path));
  const response = await fetch(path, { method: 'GET', credentials: 'omit', cache: 'no-store', redirect: 'error', mode: 'same-origin', signal, headers: { Accept: 'application/json' } });
  check(response.ok && response.headers.get('Content-Type') === 'application/json' && response.body);
  const reader = response.body.getReader(); const decoder = new TextDecoder('utf-8', { fatal: true }); let bytes = 0; let text = '';
  try { while (true) { const part = await reader.read(); if (part.done) break; bytes += part.value.byteLength; check(bytes <= 65536); text += decoder.decode(part.value, { stream: true }); } text += decoder.decode(); return JSON.parse(text); }
  finally { await reader.cancel(); reader.releaseLock(); }
}
export async function loadBundle(signal: AbortSignal): Promise<Bundle> {
  const [d, r, h] = await Promise.all(apiPaths.map((path) => readApi(path, signal)));
  return { dashboard: validateDashboard(d), research: validateResearch(r), health: validateHealth(h) };
}
export function displayFreshness(item: Evidence<unknown>, now = Date.now()): Freshness {
  if (item.observed_at === null) return 'UNKNOWN';
  const age = now - Date.parse(item.observed_at);
  return age >= 0 && age <= 30000 ? 'RECENT' : 'STALE';
}
