import { zh } from '../locales/zh-CN.js';
import { BoundaryNote, EmptyState, Panel } from '../components/ui.js';
import { AccountMetrics, EvidenceMeta, LoadNotice } from '../components/Evidence.js';
import { UsdAmount } from '../components/UsdAmount.js';
import { useData } from '../data.js';
export function Portfolio() {
  const { bundle } = useData(); const account = bundle?.dashboard.account;
  return <><LoadNotice /><AccountMetrics />
    <Panel title={zh.portfolioTitle}>
      {account?.data ? account.data.positions.length === 0 ? <p className="panel-copy">完成的来源结果报告零持仓。此空快照未经独立认证，不代表当前账户空仓。</p> : <div className="table-scroll" role="region" aria-label="持仓明细" tabIndex={0}><table><thead><tr><th scope="col">标的</th><th scope="col">数量</th><th scope="col">平均成本（USD）</th><th scope="col">当前估值 / 盈亏</th></tr></thead><tbody>{account.data.positions.map((p) => <tr key={p.symbol}><th scope="row">{p.symbol}</th><td>{p.quantity}</td><td><UsdAmount value={p.average_cost} label={`${p.symbol} 平均成本`} /></td><td>未知</td></tr>)}</tbody></table></div> : <EmptyState {...zh.portfolioEmpty} icon="portfolio" />}
      <EvidenceMeta item={account} />
    </Panel>
    <Panel title={zh.performanceTitle}><p className="panel-copy">账户盈亏未知：平均成本不是当前估值证据。净清算值、现金与购买力独立显示，不相互推导。</p><BoundaryNote>{zh.performanceText}</BoundaryNote></Panel>
  </>;
}
