import { zh } from '../locales/zh-CN.js';
import { EmptyState, Panel } from '../components/ui.js';
import { LoadNotice } from '../components/Evidence.js';
import { Icon } from '../components/Icon.js';
export function Strategies() {
  return <><LoadNotice /><Panel title={zh.strategyTitle}>
    <EmptyState {...zh.strategyEmpty} icon="strategies" />
  </Panel><Panel title={zh.researchPrinciples}><div className="principle-grid">{zh.principles.map(({ title, detail }) => <div className="principle" key={title}><Icon name="shield" /><h3>{title}</h3><p>{detail}</p></div>)}</div></Panel></>;
}
