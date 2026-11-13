import { zh } from '../locales/zh-CN.js';
import { researchUniverse } from '../model.js';
import { EmptyState, MetricCard, PageLink, Panel, StatusBadge } from '../components/ui.js';
import { Icon } from '../components/Icon.js';

export function Overview() {
  return <>
    <div className="metric-grid">
      <MetricCard label={zh.metrics.balance} detail={zh.noAccount} icon="portfolio" />
      <MetricCard label={zh.metrics.returns} detail={zh.noPerformance} icon="health" />
      <MetricCard label={zh.metrics.positions} detail={zh.noPositions} icon="layers" />
      <MetricCard label={zh.metrics.research} detail={zh.noResearch} icon="strategies" />
    </div>
    <div className="content-grid">
      <Panel title={zh.overviewActivity} accessory={<StatusBadge status="UNAVAILABLE" />}>
        <EmptyState {...zh.overviewEmpty} icon="strategies" />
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
