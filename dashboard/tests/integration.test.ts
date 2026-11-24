import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { test } from 'node:test';
import { existsSync, readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { DataContext, type LoadState } from '../src/data.js';
import { apiPaths, displayFreshness, readApi, validateDashboard, validateHealth, validateResearch, type Bundle } from '../src/api.js';
import { Overview } from '../src/pages/Overview.js';
import { Health } from '../src/pages/Health.js';
import { Portfolio } from '../src/pages/Portfolio.js';
import { Strategies } from '../src/pages/Strategies.js';
import { Trading } from '../src/pages/Trading.js';
const time = '2020-01-01T12:00:00+00:00';
const observed = '2020-01-01T11:59:50+00:00';
function fixture(): Bundle {
  return {
    dashboard: { schema_version: 1, read_at: time, execution_available: false, broker_connection: 'UNKNOWN',
      account: { availability: 'LIMITED', source_status: 'OBSERVED', observed_at: null, exported_at: time, read_at: time, trust: 'OWNER_SELECTED_UNAUTHENTICATED_RESULT', freshness: 'UNKNOWN', reason_codes: ['SOURCE_UNAUTHENTICATED', 'OBSERVATION_TIME_NOT_PUBLISHED'], data: { currency: 'USD', values: { NetLiquidation: '2000.1234567890123456789', TotalCashValue: null, BuyingPower: null, AvailableFunds: null }, positions: [], pnl: null } },
      quote: { availability: 'LIMITED', source_status: 'LIVE_QUOTE_OBSERVED', observed_at: observed, exported_at: time, read_at: time, trust: 'OWNER_SELECTED_UNAUTHENTICATED_RESULT', freshness: 'RECENT', reason_codes: ['SOURCE_UNAUTHENTICATED', 'CONTRACT_AND_TYPE_NOT_PUBLISHED', 'ONE_SHOT_ONLY'], data: { symbol: 'SPY', currency: 'USD', bid: '500.00000000000000001', ask: '500.00000000000000002', bid_received_at: observed, ask_received_at: observed, finished_at: time, exchange_timestamp: null, market_data_type: null, contract_verified: false } },
    },
    research: { schema_version: 1, read_at: time, availability: 'UNAVAILABLE', reason_codes: ['NO_SOURCE_CONFIGURED'], runs: [] },
    health: { schema_version: 1, read_at: time, service: 'READ_ONLY', broker_connection: 'UNKNOWN', execution_available: false, account: { availability: 'LIMITED', freshness: 'UNKNOWN' }, quote: { availability: 'LIMITED', freshness: 'RECENT' }, research: 'UNAVAILABLE' },
  };
}
const pages = [Overview, Health, Portfolio, Strategies, Trading];
function render(Page: typeof Overview, state: LoadState) { return renderToStaticMarkup(createElement(DataContext.Provider, { value: state }, createElement(Page))); }

test('synthetic API contracts preserve precision and original status', () => {
  const f = fixture();
  assert.equal(validateDashboard(f.dashboard).account.data?.values.NetLiquidation, '2000.1234567890123456789');
  assert.deepEqual(validateResearch(f.research).runs, []);
  assert.equal(validateHealth(f.health).broker_connection, 'UNKNOWN');
  assert.equal(displayFreshness(f.dashboard.quote, Date.parse(time)), 'RECENT');
  assert.equal(displayFreshness(f.dashboard.quote, Date.parse(time) + 21000), 'STALE');
  assert.equal(displayFreshness(f.dashboard.account), 'UNKNOWN');
});

test('Python dashboard and rendered pages agree at all four quote-age boundaries', () => {
  const bundle = fixture();
  bundle.dashboard.account.data!.positions = [{ symbol: 'MSFT', currency: 'USD', quantity: '1.025', average_cost: '99.0001' }];
  bundle.dashboard.quote.observed_at = '2020-01-01T11:59:50.123456+00:00';
  bundle.dashboard.quote.data!.bid_received_at = '2020-01-01T11:59:50.123456Z';
  bundle.dashboard.quote.data!.ask_received_at = '2020-01-01T11:59:50.123457+00:00';
  const python = existsSync('../.venv/bin/python') ? './.venv/bin/python' : 'python3';
  const output = execFileSync(python, ['-B', '-m', 'dashboard.tests.timestamp_responses'], {
    cwd: '..', input: JSON.stringify(bundle.dashboard), encoding: 'utf8',
  });
  const responses: unknown[] = JSON.parse(output);
  const expected = ['RECENT', 'RECENT', 'STALE', 'STALE'];
  assert.equal(responses.length, expected.length);
  responses.forEach((response, i) => {
    const dashboard = validateDashboard(response);
    assert.equal(dashboard.quote.freshness, expected[i]);
    const state: LoadState = { state: 'ready', bundle: { ...bundle, dashboard }, now: Date.parse(dashboard.read_at) };
    const overview = render(Overview, state);
    assert.match(overview, /2000\.1234567890123456789/);
    assert.match(overview, /500\.00000000000000001/);
    assert.ok(overview.includes(expected[i] === 'RECENT' ? '近期单次观察' : '历史 / 已过期'));
    const portfolio = render(Portfolio, state);
    assert.match(portfolio, /MSFT/);
    assert.match(portfolio, /1\.025/);
    const contradictory = structuredClone(dashboard);
    const quote = contradictory.quote;
    if (quote.freshness === 'STALE') {
      quote.freshness = 'RECENT';
      quote.reason_codes = quote.reason_codes.filter((r) => r !== 'OBSERVATION_EXPIRED');
    } else {
      quote.freshness = 'STALE';
      quote.reason_codes.push('OBSERVATION_EXPIRED');
    }
    assert.throws(() => validateDashboard(contradictory), /INVALID_RESPONSE/);
  });
});

test('timestamp syntax, calendar validity and exact ordering fail closed', () => {
  for (const invalid of [null, undefined, '2020-02-30T00:00:00Z', '2020-01-01T24:00:00Z',
    '2020-01-01T12:00:00.0000000Z', '2020-01-01T12:00:00', '2020-01-01T13:00:00+01:00',
    '2020-01-01T12:00:00-00:00', '2099-01-01T00:00:00Z']) {
    assert.throws(() => validateResearch({ ...fixture().research, read_at: invalid }), /INVALID_RESPONSE/);
  }
  for (const change of [
    (f: Bundle) => { f.dashboard.account.exported_at = '2020-01-01T12:00:00.000001Z'; },
    (f: Bundle) => { f.dashboard.quote.observed_at = '2020-01-01T11:59:50.000001Z'; },
    (f: Bundle) => { f.dashboard.quote.data!.ask_received_at = '2020-01-01T12:00:00.000001Z'; },
  ]) {
    const f = fixture();
    change(f);
    assert.throws(() => validateDashboard(f.dashboard), /INVALID_RESPONSE/);
  }
});

test('malformed contracts fail closed instead of inferring money or authorization', () => {
  const mutations = [
    (f: Bundle) => { f.dashboard.execution_available = true as false; },
    (f: Bundle) => { f.dashboard.schema_version = 2 as 1; },
    (f: Bundle) => { f.dashboard.account.data!.values.NetLiquidation = null; },
    (f: Bundle) => { f.dashboard.account.data!.values.BuyingPower = 0 as unknown as string; },
    (f: Bundle) => { f.dashboard.quote.data!.bid = '500.00000000000000003'; },
    (f: Bundle) => { f.dashboard.quote.data!.market_data_type = 1 as unknown as null; },
    (f: Bundle) => { f.dashboard.quote.source_status = 'STREAMING'; },
    (f: Bundle) => { f.dashboard.quote.observed_at = '2099-01-01T00:00:00Z'; },
    (f: Bundle) => { f.dashboard.account.data!.positions = null as unknown as []; },
    (f: Bundle) => { Object.assign(f.dashboard.account.data!, { account_id: 'SYNTHETIC_PRIVATE' }); },
  ];
  for (const mutate of mutations) { const f = fixture(); mutate(f); assert.throws(() => validateDashboard(f.dashboard), /INVALID_RESPONSE/); }
});

test('all five pages have loading and fail-closed error states without old values', () => {
  for (const Page of pages) {
    const loading = render(Page, { state: 'loading', bundle: null, now: Date.now() });
    assert.match(loading, /正在读取本地显示快照/);
    const error = render(Page, { state: 'error', bundle: null, now: Date.now() });
    assert.match(error, /读取失败，数据已隐藏/);
    assert.doesNotMatch(error, /2000\.123456789|500\.000000/);
    assert.doesNotMatch(error, /<(?:form|input)\b/);
  }
});

test('available views show account and stale quote evidence with research unavailable', () => {
  const state: LoadState = { state: 'ready', bundle: fixture(), now: Date.parse(time) + 31000 };
  const overview = render(Overview, state);
  assert.match(overview, /2000\.1234567890123456789/);
  assert.match(overview, /500\.00000000000000001/);
  assert.match(overview, /历史 \/ 已过期/);
  assert.match(overview, /LIVE_QUOTE_OBSERVED/);
  assert.doesNotMatch(overview, /持续实时|实时连接|data-status="CONNECTED"/);
  const portfolio = render(Portfolio, state);
  assert.match(portfolio, /来源结果报告零持仓/);
  assert.match(portfolio, /未经独立认证/);
  assert.match(portfolio, /账户盈亏未知/);
  assert.match(render(Strategies, state), /V0.2 研究数据接入不可用/);
  assert.doesNotMatch(portfolio, /0\.02|0\.1<\/dd>/);
  for (const Page of [Health, Trading]) assert.match(render(Page, state), /历史 \/ 已过期/);
});

test('rounded account, quote and position amounts disclose their unchanged exact values', () => {
  const bundle = fixture();
  bundle.dashboard.account.data!.values.TotalCashValue = '0.0000';
  bundle.dashboard.account.data!.positions = [
    { symbol: 'MSFT', currency: 'USD', quantity: '1.025', average_cost: '9999.995' },
  ];
  validateDashboard(bundle.dashboard);
  const original = structuredClone(bundle);
  const state: LoadState = { state: 'ready', bundle, now: Date.parse(time) };
  const overview = render(Overview, state);
  assert.match(overview, /usd-display">约 2,000\.12<\/span>/);
  assert.match(overview, /usd-display">0\.00<\/span>.*?<code class="usd-exact">0\.0000<\/code>/);
  assert.equal((overview.match(/class="metric-value financial-value">未知<\/div>/g) ?? []).length, 2);
  const quotes = [...overview.matchAll(/<details class="usd-amount"><summary><span class="usd-display">约 500\.00 USD<\/span><span class="sr-only">，查看SPY ([买卖])价原始金额（USD）<\/span><\/summary><code class="usd-exact">(.*?)<\/code><\/details>/g)];
  assert.deepEqual(quotes.map(([, side, raw]) => [side, raw]), [
    ['买', '500.00000000000000001'],
    ['卖', '500.00000000000000002'],
  ]);
  const portfolio = render(Portfolio, state);
  assert.match(portfolio, /<td>1\.025<\/td><td><details class="usd-amount"><summary>/);
  assert.match(portfolio, /usd-display">约 10,000\.00<\/span>/);
  assert.match(portfolio, /查看MSFT 平均成本原始金额（USD）<\/span><\/summary><code class="usd-exact">9999\.995<\/code>/);
  assert.deepEqual(bundle, original);
});

test('USD disclosures can wrap at existing mobile card and table boundaries', () => {
  const css = readFileSync('src/styles/app.css', 'utf8');
  assert.match(css, /\.metric-grid\s*\{\s*display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)/);
  assert.match(css, /@media \(max-width: 1100px\) \{[^@]*\.metric-grid\s*\{\s*grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(css, /@media \(max-width: 380px\) \{[^@]*\.metric-grid\s*\{\s*grid-template-columns: 1fr/);
  assert.match(css, /\.quote-values\s*\{[^}]*flex-wrap: wrap/);
  assert.match(css, /\.quote-values > div\s*\{[^}]*min-width: 0/);
  assert.match(css, /\.table-scroll\s*\{[^}]*overflow-x: auto/);
  assert.match(css, /\.usd-amount\s*\{[^}]*white-space: normal; overflow-wrap: anywhere/);
  assert.match(css, /\.usd-exact\s*\{[^}]*max-inline-size: 24ch;[^}]*user-select: all/);
});

test('unknown holdings stay distinct from an empty completed report', () => {
  const f = fixture();
  Object.assign(f.dashboard.account, { availability: 'UNAVAILABLE', source_status: null, data: null, trust: null, observed_at: null, freshness: 'UNKNOWN', reason_codes: ['NO_DATA'] });
  validateDashboard(f.dashboard);
  const html = render(Portfolio, { state: 'ready', bundle: f, now: Date.now() });
  assert.match(html, /不会把缺失数据显示为零余额或空仓/);
  assert.doesNotMatch(html, /来源结果报告零持仓/);
});

test('client rejects research availability, payloads and reasons outside V0.2', () => {
  const { research, health } = fixture();
  for (const change of [{ availability: 'AVAILABLE' }, { runs: [{ total_return: '0.1' }] }, { reason_codes: ['HISTORICAL_RESEARCH'] }]) {
    assert.throws(() => validateResearch({ ...research, ...change }), /INVALID_RESPONSE/);
  }
  assert.throws(() => validateHealth({ ...health, research: 'AVAILABLE' }), /INVALID_RESPONSE/);
});

test('only fixed same-origin GETs with redirect rejection are sent', async () => {
  const original = globalThis.fetch;
  const calls: [unknown, RequestInit | undefined][] = [];
  globalThis.fetch = async (input, init) => { calls.push([input, init]); return new Response('{}', { headers: { 'Content-Type': 'application/json' } }); };
  try {
    for (const path of apiPaths) await readApi(path, new AbortController().signal);
    assert.equal(calls.length, 3);
    for (const [path, options] of calls) { assert.ok(apiPaths.includes(path as typeof apiPaths[number])); assert.equal(options?.method, 'GET'); assert.equal(options?.credentials, 'omit'); assert.equal(options?.mode, 'same-origin'); assert.equal(options?.redirect, 'error'); assert.equal(options?.body, undefined); }
    await assert.rejects(readApi('https://evil.test' as typeof apiPaths[number], new AbortController().signal));
    assert.equal(calls.length, 3);
  } finally { globalThis.fetch = original; }
});

test('bounded client rejects oversized and non-JSON responses', async () => {
  const original = globalThis.fetch;
  try {
    for (const [body, type] of [['x'.repeat(65537), 'application/json'], ['{}', 'text/html'], ['broken', 'application/json']]) {
      globalThis.fetch = async () => new Response(body, { headers: { 'Content-Type': type } });
      await assert.rejects(readApi(apiPaths[0], new AbortController().signal));
    }
  } finally { globalThis.fetch = original; }
});

test('mobile navigation, keyboard focus and theme behavior remain wired', () => {
  const app = readFileSync('src/App.tsx', 'utf8');
  assert.match(app, /aria-expanded=\{menuOpen\}/); assert.match(app, /aria-controls="sidebar-content"/);
  assert.match(app, /event\.key === 'Escape'/); assert.match(app, /menuRef\.current\?\.focus\(\)/);
  assert.match(app, /headingRef\.current\?\.focus\(\)/); assert.match(app, /media\.addEventListener\('change', apply\)/);
  assert.match(readFileSync('src/styles/app.css', 'utf8'), /sidebar-content\.is-open/);
  assert.match(app, /重读本地快照/);
  assert.doesNotMatch(readFileSync('src/pages/Trading.tsx', 'utf8'), /<(?:button|input|form)\b/);
});
