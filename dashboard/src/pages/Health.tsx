import { zh } from '../locales/zh-CN.js';
import { serviceStates } from '../model.js';
import { BoundaryNote, Panel, StatusBadge } from '../components/ui.js';
import { Icon } from '../components/Icon.js';

export function Health() {
  return <>
    <Panel title={zh.healthTitle} description={zh.healthDescription}>
      <ul className="service-list">{serviceStates.map(({ id, status }) => <li key={id}><div className="service-icon"><Icon name={id === 'risk' ? 'shield' : 'layers'} /></div><div className="service-copy"><h3>{zh.services[id].title}</h3><p>{zh.services[id].detail}</p></div><StatusBadge status={status} /></li>)}</ul>
    </Panel>
    <Panel title={zh.healthBoundary}><p className="panel-copy">{zh.healthBoundaryText}</p><BoundaryNote>{zh.healthUnknown}</BoundaryNote></Panel>
  </>;
}
