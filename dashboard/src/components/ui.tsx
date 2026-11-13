import { useId, type ReactNode } from 'react';
import { zh } from '../locales/zh-CN.js';
import type { DataStatus, PageId } from '../model.js';
import { Icon, type IconName } from './Icon.js';

export function StatusBadge({ status }: { status: DataStatus }) {
  const label = { UNKNOWN: zh.unknown, UNAVAILABLE: zh.unavailable, NOT_CONNECTED: zh.unconnected }[status];
  return <span className="status-badge" data-status={status}><span className="status-dot" />{label}</span>;
}

export function Panel({ title, description, accessory, children, className = '' }: { title: string; description?: string; accessory?: ReactNode; children: ReactNode; className?: string }) {
  const id = useId();
  return <section className={`panel ${className}`} aria-labelledby={id}>
    <div className="panel-heading"><div><h2 id={id}>{title}</h2>{description && <p>{description}</p>}</div>{accessory}</div>
    {children}
  </section>;
}

export function MetricCard({ label, detail, icon }: { label: string; detail: string; icon: IconName }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><Icon name={icon} /></div><div className="metric-value">{zh.unknown}</div><p>{detail}</p></div>;
}

export function EmptyState({ title, description, icon = 'layers', compact = false }: { title: string; description: string; icon?: IconName; compact?: boolean }) {
  return <div className={`empty-state ${compact ? 'empty-compact' : ''}`}><div className="empty-icon"><Icon name={icon} /></div><h3>{title}</h3><p>{description}</p></div>;
}

export function PageLink({ page, children }: { page: PageId; children: ReactNode }) {
  return <a className="text-link" href={`#/${page}`}>{children}<Icon name="arrow" /></a>;
}

export function BoundaryNote({ children }: { children: ReactNode }) {
  return <div className="boundary-note"><Icon name="shield" /><p>{children}</p></div>;
}
