import { zh } from '../locales/zh-CN.js';
import { BoundaryNote, EmptyState, MetricCard, Panel, StatusBadge } from '../components/ui.js';

export function Portfolio() {
  return <>
    <div className="metric-grid portfolio-metrics"><MetricCard label={zh.metrics.balance} detail={zh.noAccount} icon="portfolio" /><MetricCard label={zh.metrics.returns} detail={zh.noPerformance} icon="health" /><MetricCard label={zh.metrics.positions} detail={zh.noPositions} icon="layers" /></div>
    <div className="content-grid"><Panel title={zh.portfolioTitle} accessory={<StatusBadge status="NOT_CONNECTED" />}><EmptyState {...zh.portfolioEmpty} icon="portfolio" /></Panel><Panel title={zh.allocationTitle}><EmptyState {...zh.allocationEmpty} compact /></Panel></div>
    <Panel title={zh.performanceTitle}><p className="panel-copy">{zh.performanceText}</p><BoundaryNote>{zh.portfolioNote}</BoundaryNote></Panel>
  </>;
}
