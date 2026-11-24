// The only reviewed network primitive. No arbitrary URL, method, body, or credentials.
export const apiPaths = ['/api/v1/dashboard', '/api/v1/research/runs', '/api/v1/health'] as const;
export type Availability = 'AVAILABLE' | 'LIMITED' | 'UNAVAILABLE' | 'ERROR';
export type Freshness = 'UNKNOWN' | 'RECENT' | 'STALE';
export interface Position { symbol: string; currency: 'USD'; quantity: string; average_cost: string }
export interface AccountData { currency: 'USD'; values: Record<'NetLiquidation' | 'TotalCashValue' | 'BuyingPower' | 'AvailableFunds', string | null>; positions: Position[]; pnl: null }
export interface QuoteData { symbol: 'SPY'; currency: 'USD'; bid: string; ask: string; bid_received_at: string; ask_received_at: string; finished_at: string; exchange_timestamp: null; market_data_type: null; contract_verified: false }
export interface Evidence<T> { availability: Availability; source_status: string | null; observed_at: string | null; exported_at: string | null; read_at: string; trust: string | null; freshness: Freshness; reason_codes: string[]; data: T | null }
export interface Dashboard { schema_version: 1; read_at: string; execution_available: false; broker_connection: 'UNKNOWN'; account: Evidence<AccountData>; quote: Evidence<QuoteData> }
export interface Research { schema_version: 1; read_at: string; runs: []; availability: 'UNAVAILABLE'; reason_codes: ['NO_SOURCE_CONFIGURED'] }
export interface Health { schema_version: 1; read_at: string; service: 'READ_ONLY'; broker_connection: 'UNKNOWN'; execution_available: false; account: { availability: Availability; freshness: Freshness }; quote: { availability: Availability; freshness: Freshness }; research: 'UNAVAILABLE' }
export interface Bundle { dashboard: Dashboard; research: Research; health: Health }
const statuses = ['AVAILABLE', 'LIMITED', 'UNAVAILABLE', 'ERROR'];
const freshness = ['UNKNOWN', 'RECENT', 'STALE'];
const symbols = ['SPY', 'QQQ', 'NVDA', 'AMD', 'MSFT'];
const accountReasons = ['SOURCE_UNAUTHENTICATED', 'OBSERVATION_TIME_NOT_PUBLISHED'];
const quoteReasons = ['SOURCE_UNAUTHENTICATED', 'CONTRACT_AND_TYPE_NOT_PUBLISHED', 'ONE_SHOT_ONLY'];
const reasons = [...accountReasons, ...quoteReasons, 'NO_SOURCE_CONFIGURED', 'NO_DATA', 'INVALID_SNAPSHOT', 'OBSERVATION_EXPIRED'];
function check(value: unknown): asserts value { if (!value) throw new Error('INVALID_RESPONSE'); }
function object(value: unknown, fields: string[]): Record<string, unknown> {
  check(value !== null && typeof value === 'object' && !Array.isArray(value));
  const record = value as Record<string, unknown>;
  check(Object.keys(record).sort().join(',') === [...fields].sort().join(','));
  return record;
}
const microsPerMillisecond = 1000n;
const recentQuoteMicros = 30_000_000n;

function timestampMicros(value: unknown): bigint {
  check(typeof value === 'string' && value.length <= 32);
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|\+00:00)$/.exec(value);
  check(match && match[1] >= '2000-01-01T00:00:00');
  const seconds = match[1];
  const epochMillis = Date.parse(seconds + 'Z');
  // Date.parse normalizes some invalid dates. Require the same calendar fields back.
  check(Number.isFinite(epochMillis) && new Date(epochMillis).toISOString().slice(0, 19) === seconds);
  const fraction = (match[2] ?? '').padEnd(6, '0');
  return BigInt(epochMillis) * microsPerMillisecond + BigInt(fraction);
}
function decimal(value: unknown): asserts value is string {
  check(typeof value === 'string' && value.length <= 128 && /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]{1,3})?$/.test(value));
  check(compareDecimals(value, '1e100') < 0 && compareDecimals(value, '-1e100') > 0);
}
function reasonList(value: unknown): asserts value is string[] { check(Array.isArray(value) && value.length <= 8 && value.every((r) => typeof r === 'string' && reasons.includes(r))); }
function base(record: Record<string, unknown>): bigint {
  check(record.schema_version === 1);
  const readAt = timestampMicros(record.read_at);
  // The wall clock can check the envelope only to its native millisecond precision.
  // All relationships within the response use its exact timestamps.
  check(readAt / microsPerMillisecond <= BigInt(Date.now()));
  return readAt;
}
function evidence(value: unknown, kind: 'account' | 'quote', readAt: bigint) {
  const item = object(value, ['availability', 'source_status', 'observed_at', 'exported_at', 'read_at', 'trust', 'freshness', 'reason_codes', 'data']);
  check(statuses.includes(String(item.availability)) && freshness.includes(String(item.freshness))); reasonList(item.reason_codes);
  const exportedAt = item.exported_at === null ? null : timestampMicros(item.exported_at);
  check(exportedAt === null || exportedAt <= readAt);
  if (item.data === null) {
    check(['UNAVAILABLE', 'ERROR'].includes(String(item.availability)) && item.source_status === null && item.observed_at === null && item.trust === null && item.freshness === 'UNKNOWN');
    return;
  }
  check(item.availability === 'LIMITED' && item.trust === 'OWNER_SELECTED_UNAUTHENTICATED_RESULT' && exportedAt !== null);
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
    check(item.source_status === 'LIVE_QUOTE_OBSERVED');
    const data = object(item.data, ['symbol', 'currency', 'bid', 'ask', 'bid_received_at', 'ask_received_at', 'finished_at', 'exchange_timestamp', 'market_data_type', 'contract_verified']);
    check(data.symbol === 'SPY' && data.currency === 'USD' && data.exchange_timestamp === null && data.market_data_type === null && data.contract_verified === false);
    decimal(data.bid); decimal(data.ask); check(compareDecimals(data.bid, '0') > 0 && compareDecimals(data.ask, '0') > 0 && compareDecimals(data.bid, data.ask) <= 0);
    const bidAt = timestampMicros(data.bid_received_at);
    const askAt = timestampMicros(data.ask_received_at);
    const finishedAt = timestampMicros(data.finished_at);
    const earliest = bidAt < askAt ? bidAt : askAt;
    check(timestampMicros(item.observed_at) === earliest);
    check(bidAt <= finishedAt && askAt <= finishedAt && finishedAt <= exportedAt);
    check(finishedAt - earliest <= 120_000_000n);
    check(item.freshness === (readAt - earliest <= recentQuoteMicros ? 'RECENT' : 'STALE'));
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
  const r = object(value, ['schema_version', 'read_at', 'execution_available', 'broker_connection', 'account', 'quote']);
  const readAt = base(r);
  check(r.execution_available === false && r.broker_connection === 'UNKNOWN');
  evidence(r.account, 'account', readAt);
  evidence(r.quote, 'quote', readAt);
  check((r.account as Evidence<unknown>).read_at === r.read_at && (r.quote as Evidence<unknown>).read_at === r.read_at);
  return value as Dashboard;
}
export function validateResearch(value: unknown): Research {
  const r = object(value, ['schema_version', 'read_at', 'runs', 'availability', 'reason_codes']);
  base(r);
  check(r.availability === 'UNAVAILABLE' && Array.isArray(r.runs) && r.runs.length === 0);
  check(Array.isArray(r.reason_codes) && r.reason_codes.length === 1 && r.reason_codes[0] === 'NO_SOURCE_CONFIGURED');
  return value as Research;
}
export function validateHealth(value: unknown): Health {
  const r = object(value, ['schema_version', 'read_at', 'service', 'broker_connection', 'execution_available', 'account', 'quote', 'research']); base(r); check(r.service === 'READ_ONLY' && r.broker_connection === 'UNKNOWN' && r.execution_available === false && r.research === 'UNAVAILABLE');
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
  // Use the validated server state until the local display clock advances past read_at.
  const displayAt = BigInt(now) * microsPerMillisecond;
  if (displayAt <= timestampMicros(item.read_at)) return item.freshness;
  return displayAt - timestampMicros(item.observed_at) <= recentQuoteMicros ? 'RECENT' : 'STALE';
}
