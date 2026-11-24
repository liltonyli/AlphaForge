import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { Overview } from '../src/pages/Overview.js';
import { Health } from '../src/pages/Health.js';
import { Portfolio } from '../src/pages/Portfolio.js';
import { Trading } from '../src/pages/Trading.js';
import { Strategies } from '../src/pages/Strategies.js';
import { StatusBadge } from '../src/components/ui.js';
import { ThemePicker } from '../src/components/ThemePicker.js';
import { Icon, type IconName } from '../src/components/Icon.js';
import { pageFromHash, researchUniverse } from '../src/model.js';
import { parseTheme, readTheme, resolveTheme, saveTheme, themeKey } from '../src/preferences.js';

test('all page hashes resolve; unknown and malformed hashes safely fall back', () => {
  for (const page of ['overview', 'health', 'portfolio', 'strategies', 'trading']) assert.equal(pageFromHash(`#/${page}`), page);
  for (const hash of ['', '#/orders', '#/%E0%A4%A', '#/portfolio/extra', '#main-content']) assert.equal(pageFromHash(hash), 'overview');
});

test('production pages show missing evidence without financial values or action controls', () => {
  for (const Page of [Overview, Health, Portfolio, Strategies, Trading]) {
    const html = renderToStaticMarkup(createElement(Page));
    const text = html.replace(/<[^>]*>/g, '').replace(/V\d+\.\d+/g, 'version');
    assert.doesNotMatch(text, /(?:\$|USD|CNY|[¥￥]|\d[,.]\d|\d\s*%)/);
    assert.doesNotMatch(html, /<(?:button|form|input)\b/);
    assert.doesNotMatch(html, /data-status="(?:CONNECTED|RUNNING|HEALTHY)"/);
  }
  const portfolio = renderToStaticMarkup(createElement(Portfolio));
  assert.match(portfolio, /未连接账户/);
  assert.match(portfolio, /未知/);
  assert.match(portfolio, /不会把缺失数据显示为零余额或空仓/);
  assert.match(renderToStaticMarkup(createElement(Strategies)), /不代表任何策略已启动/);
});

test('configured universe is scope only, with no prices or positions', () => {
  assert.deepEqual(researchUniverse.map(({ symbol }) => symbol), ['SPY', 'QQQ', 'NVDA', 'AMD', 'MSFT']);
  assert.ok(researchUniverse.every((asset) => Object.keys(asset).sort().join() === 'symbol,type'));
  const html = renderToStaticMarkup(createElement(Overview));
  assert.match(html, /不代表持仓或投资建议/);
  assert.equal((html.match(/data-status="NOT_CONNECTED"/g) ?? []).length, 5);
  assert.equal((html.match(/scope="col"/g) ?? []).length, 4);
  assert.equal((html.match(/scope="row"/g) ?? []).length, 5);
});

test('service presentation never infers Broker connection or execution readiness', () => {
  const html = renderToStaticMarkup(createElement(Health));
  assert.match(html, /Broker 当前连接/);
  assert.match(html, /未知 · 未执行探测/);
  assert.match(html, /执行功能不可用/);
  assert.match(html, /不能提供针对其他本机进程的操作系统隔离/);
});

test('internal status codes are localized instead of leaking into visible labels', () => {
  for (const [status, label] of [['UNKNOWN', '未知'], ['UNAVAILABLE', '不可用'], ['NOT_CONNECTED', '未接入']] as const) {
    const html = renderToStaticMarkup(createElement(StatusBadge, { status }));
    const text = html.replace(/<[^>]*>/g, '');
    assert.equal(text, label);
  }
});

test('theme parsing and system resolution reject invalid persisted input', () => {
  assert.equal(parseTheme('dark'), 'dark');
  assert.equal(parseTheme('light'), 'light');
  for (const value of [null, '', 'auto', '<script>', 'system']) assert.equal(parseTheme(value), 'system');
  assert.equal(resolveTheme('system', true), 'dark');
  assert.equal(resolveTheme('system', false), 'light');
  assert.equal(resolveTheme('light', true), 'light');
  assert.equal(resolveTheme('dark', false), 'dark');
});

test('blocked browser storage cannot prevent in-memory appearance selection', () => {
  const blocked = { getItem() { throw new Error('Synthetic storage failure'); }, setItem() { throw new Error('Synthetic storage failure'); } };
  assert.equal(readTheme(blocked), 'system');
  assert.doesNotThrow(() => saveTheme(blocked, 'dark'));
  let saved: [string, string] | undefined;
  saveTheme({ setItem(key, value) { saved = [key, value]; } }, 'light');
  assert.deepEqual(saved, [themeKey, 'light']);
});

test('theme picker exposes a labeled native radio group with one active option', () => {
  const html = renderToStaticMarkup(createElement(ThemePicker, { value: 'system', onChange() {} }));
  assert.match(html, /<legend>外观模式<\/legend>/);
  assert.equal((html.match(/type="radio"/g) ?? []).length, 3);
  assert.equal((html.match(/checked=""/g) ?? []).length, 1);
  for (const label of ['跟随系统', '浅色', '深色']) assert.ok(html.includes(label));
});

test('all icons have intrinsic dimensions even before CSS is available', () => {
  const names: IconName[] = ['overview', 'health', 'portfolio', 'strategies', 'trading', 'arrow', 'shield', 'layers', 'menu', 'close'];
  for (const name of names) {
    const html = renderToStaticMarkup(createElement(Icon, { name }));
    assert.match(html, /width="20"/);
    assert.match(html, /height="20"/);
    assert.match(html, /viewBox="0 0 24 24"/);
  }
});

test('styles load externally under the strict CSP instead of Vite inline injection', () => {
  const html = readFileSync('index.html', 'utf8');
  const main = readFileSync('src/main.tsx', 'utf8');
  assert.match(html, /style-src 'self';/);
  assert.doesNotMatch(html, /unsafe-inline/);
  const sheets = [...html.matchAll(/<link rel="stylesheet" href="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(sheets, ['/src/styles/tokens.css', '/src/styles/app.css']);
  for (const sheet of sheets) assert.ok(readFileSync(`.${sheet}`, 'utf8').length > 0);
  assert.doesNotMatch(main, /import\s+['"][^'"]+\.css['"]/);
});
