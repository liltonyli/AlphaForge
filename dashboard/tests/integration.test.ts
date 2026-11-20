import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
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
    research: { schema_version: 1, read_at: time, availability: 'AVAILABLE', reason_codes: ['HISTORICAL_RESEARCH'], runs: [{ run_id: 'a'.repeat(32), generated_at: time, strategy: 'moving_average_trend', illustrative: true, metrics: { total_return: '0.1', maximum_drawdown: '0.02', annualized_return: null }, freshness: 'STALE', reason_codes: ['HISTORICAL_RESEARCH'], verification: 'COMPLETE_INVENTORY_SHA256' }] },
    health: { schema_version: 1, read_at: time, service: 'READ_ONLY', broker_connection: 'UNKNOWN', execution_available: false, account: { availability: 'LIMITED', freshness: 'UNKNOWN' }, quote: { availability: 'LIMITED', freshness: 'RECENT' }, research: 'AVAILABLE' },
  };
}
const pages = [Overview, Health, Portfolio, Strategies, Trading];
function render(Page: typeof Overview, state: LoadState) { return renderToStaticMarkup(createElement(DataContext.Provider, { value: state }, createElement(Page))); }

test('synthetic API contracts preserve precision and original status', () => {
  const f = fixture();
  assert.equal(validateDashboard(f.dashboard).account.data?.values.NetLiquidation, '2000.1234567890123456789');
  assert.equal(validateResearch(f.research).runs[0].illustrative, true);
  assert.equal(validateHealth(f.health).broker_connection, 'UNKNOWN');
  assert.equal(displayFreshness(f.dashboard.quote, Date.parse(time)), 'RECENT');
  assert.equal(displayFreshness(f.dashboard.quote, Date.parse(time) + 21000), 'STALE');
  assert.equal(displayFreshness(f.dashboard.account), 'UNKNOWN');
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

test('available views keep actual account, synthetic research, and stale quote separate', () => {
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
  assert.match(render(Strategies, state), /合成研究示例/);
  assert.doesNotMatch(portfolio, /0\.02|0\.1<\/dd>/);
  for (const Page of [Health, Trading]) assert.match(render(Page, state), /历史 \/ 已过期/);
});

test('unknown holdings stay distinct from an empty completed report', () => {
  const f = fixture();
  Object.assign(f.dashboard.account, { availability: 'UNAVAILABLE', source_status: null, data: null, trust: null, observed_at: null, freshness: 'UNKNOWN', reason_codes: ['NO_DATA'] });
  validateDashboard(f.dashboard);
  const html = render(Portfolio, { state: 'ready', bundle: f, now: Date.now() });
  assert.match(html, /不会把缺失数据显示为零余额或空仓/);
  assert.doesNotMatch(html, /来源结果报告零持仓/);
});

test('invalid research displays a validation failure with no research metrics', () => {
  const f = fixture(); f.research = { ...f.research, availability: 'ERROR', runs: [], reason_codes: ['INVALID_PUBLICATION'] };
  validateResearch(f.research);
  assert.match(render(Strategies, { state: 'ready', bundle: f, now: Date.now() }), /研究发布校验失败/);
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
