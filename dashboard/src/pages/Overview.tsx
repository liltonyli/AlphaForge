import { zh } from '../locales/zh-CN.js';
import { researchUniverse } from '../model.js';
import { PageLink, Panel, StatusBadge } from '../components/ui.js';
import { Icon } from '../components/Icon.js';

import { AccountMetrics, EvidenceMeta, LoadNotice, QuotePanel } from '../components/Evidence.js';
import { useData } from '../data.js';

export function Overview() {
  const { bundle } = useData();
  return <><LoadNotice />
    <AccountMetrics /><QuotePanel />
    <div className="content-grid">
      <Panel title={zh.overviewActivity} >
        <p className="panel-copy">{bundle?.research.availability === 'ERROR' ? '研究发布校验失败' : bundle?.research.runs.length ? `已验证 ${bundle.research.runs.length} 份完整历史研究发布；与账户数据分开展示。` : '尚无已验证的完整研究发布。'}</p><EvidenceMeta item={bundle?.dashboard.account} />
        <div className="panel-bottom"><PageLink page="strategies">{zh.researchLink}</PageLink></div>
      </Panel>
      <Panel title={zh.scopeTitle} className="scope-panel">
        <div className="scope-art" aria-hidden="true"><Icon name="layers" /></div>
        <p className="scope-description">{zh.scopeText}</p>
        <ul className="scope-list">{zh.scopeItems.map((text) => <li key={text}>{text}</li>)}</ul>
        <div className="panel-bottom"><PageLink page="health">{zh.healthLink}</PageLink></div>
      </Panel>
    </div>
    <Panel title={zh.observationTitle} description={zh.observationDescription}>
      <div className="table-scroll" role="region" aria-label={zh.observationTitle} tabIndex={0}>
        <table><caption className="sr-only">{zh.universeNote}</caption><thead><tr>{Object.values(zh.columns).map((label) => <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{researchUniverse.map(({ symbol, type }) => <tr key={symbol}><th scope="row"><span className="symbol-mark" aria-hidden="true">{symbol.slice(0, 1)}</span>{symbol}</th><td>{zh.assetTypes[type]}</td><td className="muted">{zh.unavailable}</td><td><StatusBadge status="NOT_CONNECTED" /></td></tr>)}</tbody>
        </table>
      </div>
      <p className="table-note">{zh.universeNote}</p>
    </Panel>
  </>;
}
