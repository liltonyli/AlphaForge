import { zh } from '../locales/zh-CN.js';
import { EmptyState, Panel, StatusBadge } from '../components/ui.js';
import { Icon } from '../components/Icon.js';

export function Strategies() {
  return <>
    <Panel title={zh.strategyTitle} accessory={<StatusBadge status="UNAVAILABLE" />}><EmptyState {...zh.strategyEmpty} icon="strategies" /></Panel>
    <Panel title={zh.researchPrinciples}><div className="principle-grid">{zh.principles.map(({ title, detail }) => <div className="principle" key={title}><Icon name="shield" /><h3>{title}</h3><p>{detail}</p></div>)}</div></Panel>
  </>;
}
