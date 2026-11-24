import type { Evidence } from '../api.js';
import { displayFreshness } from '../api.js';
import { useData } from '../data.js';
import { Panel } from './ui.js';
import { UsdAmount } from './UsdAmount.js';
const reasons: Record<string, string> = {
  SOURCE_UNAUTHENTICATED: '原始结果未经独立认证', OBSERVATION_TIME_NOT_PUBLISHED: '源记录未发布观察时间',
  CONTRACT_AND_TYPE_NOT_PUBLISHED: '源记录未发布完整合约与行情类型，无法独立核验', ONE_SHOT_ONLY: '已结束的单次观察，非持续订阅',
  NO_SOURCE_CONFIGURED: 'Owner 尚未选择显示来源', NO_DATA: '未发现已发布显示快照', INVALID_SNAPSHOT: '快照校验失败，已隐藏数据',
  OBSERVATION_EXPIRED: '历史观察，不代表当前行情',
};
export const availabilityLabels = { AVAILABLE: '可用', LIMITED: '受限证据', UNAVAILABLE: '不可用', ERROR: '校验失败' };
export function LoadNotice() {
  const { state } = useData();
  return state === 'loading' ? <p className="data-notice" role="status">正在读取本地显示快照…</p> : state === 'error' ? <p className="data-notice" role="alert">读取失败，数据已隐藏。请检查本地只读服务；重读不会连接券商。</p> : null;
}
export function EvidenceMeta({ item }: { item?: Evidence<unknown> }) {
  const { now } = useData();
  if (!item) return <p className="panel-copy">未配置显示来源，状态未知。</p>;
  const fresh = displayFreshness(item, now);
  return <div className="evidence-meta" data-freshness={fresh}>
    <p><strong>{availabilityLabels[item.availability]}</strong> · {fresh === 'STALE' ? '历史 / 已过期' : fresh === 'RECENT' ? '近期单次观察 · 非实时订阅' : '时效未知'}</p>
    <dl><dt>原始来源状态</dt><dd>{item.source_status ?? '未知'}</dd><dt>原始观察时间</dt><dd>{item.observed_at ?? '未知（源记录未提供）'}</dd><dt>导出时间</dt><dd>{item.exported_at ?? '未知'}</dd><dt>API 读取时间</dt><dd>{item.read_at}</dd></dl>
    <ul>{item.reason_codes.filter((r) => r !== 'OBSERVATION_EXPIRED').map((r) => <li key={r}>{reasons[r]}</li>)}</ul>
    {fresh === 'STALE' && <p>历史观察，不代表当前行情或订单时效。</p>}
  </div>;
}
export function AccountMetrics() {
  const { bundle } = useData(); const data = bundle?.dashboard.account.data;
  const labels = { NetLiquidation: '账户净清算值', TotalCashValue: '现金', BuyingPower: '购买力', AvailableFunds: '可用资金' } as const;
  return <div className="metric-grid">{Object.entries(labels).map(([key, label]) => {
    const value = data?.values[key as keyof typeof labels];
    return <div className="metric-card" key={key}>
      <div className="metric-top">{label}</div>
      <div className="metric-value financial-value">{value == null ? '未知' : <UsdAmount value={value} label={label} />}</div>
      <p>{value == null ? '源记录未提供' : 'USD · 来源声明值'}</p>
    </div>;
  })}</div>;
}
export function QuotePanel() {
  const { bundle } = useData(); const quote = bundle?.dashboard.quote;
  return <Panel title="SPY 行情证据" description="只读显示已完成的单次观察，不建立连接或订阅。">
    {quote?.data ? <>
      <div className="quote-values">
        <div>买价（bid）<UsdAmount value={quote.data.bid} label="SPY 买价" showCurrency /></div>
        <div>卖价（ask）<UsdAmount value={quote.data.ask} label="SPY 卖价" showCurrency /></div>
      </div>
      <p className="panel-copy">交易所时间未知；合约身份和行情类型未独立核验。不能据此推断可成交流动性、BUY 权限或当前 Broker 连接。</p>
    </> : <p className="panel-copy">行情不可用；不会以零替代未知价格。</p>}
    <EvidenceMeta item={quote} />
  </Panel>;
}
