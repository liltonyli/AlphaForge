import { zh } from '../locales/zh-CN.js';
import { EmptyState, Panel } from '../components/ui.js';
import { LoadNotice } from '../components/Evidence.js';
import { Icon } from '../components/Icon.js';
import { useData } from '../data.js';
const strategyLabels: Record<string, string> = { moving_average_trend: '均线趋势', breakout_momentum: '突破动量', rsi_mean_reversion: 'RSI 均值回归', zscore_mean_reversion: 'Z 分数均值回归' };
export function Strategies() {
  const { bundle } = useData(); const research = bundle?.research;
  return <><LoadNotice /><Panel title={zh.strategyTitle}>
    {research?.availability === 'ERROR' ? <p className="data-notice" role="alert">研究发布校验失败。未展示任何未经完整库存与 SHA-256 校验的结果。</p> : research?.runs.length ? <div className="research-runs">{research.runs.map((run) => <article key={run.run_id} className="research-run"><h3>{strategyLabels[run.strategy]}</h3><p>{run.illustrative ? '合成研究示例' : '历史研究'} · 历史 / 已过期 · 完整发布文件哈希已核对</p><p>生成时间：{run.generated_at}</p><dl><dt>总收益率（比率）</dt><dd>{run.metrics.total_return ?? '未知'}</dd><dt>最大回撤（比率）</dt><dd>{run.metrics.maximum_drawdown ?? '未知'}</dd><dt>年化收益率（比率）</dt><dd>{run.metrics.annualized_return ?? '未知'}</dd></dl><p>仅为研究描述，不代表真实账户收益、策略已启动或未来获利。哈希对应关系不构成来源认证或方法有效性证明。</p></article>)}</div> : <EmptyState {...zh.strategyEmpty} icon="strategies" />}
  </Panel><Panel title={zh.researchPrinciples}><div className="principle-grid">{zh.principles.map(({ title, detail }) => <div className="principle" key={title}><Icon name="shield" /><h3>{title}</h3><p>{detail}</p></div>)}</div></Panel></>;
}
