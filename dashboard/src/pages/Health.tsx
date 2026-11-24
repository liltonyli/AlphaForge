import { BoundaryNote, Panel } from '../components/ui.js';
import { availabilityLabels, EvidenceMeta, LoadNotice } from '../components/Evidence.js';
import { useData } from '../data.js';
export function Health() {
  const { bundle, state } = useData();
  return <><LoadNotice /><Panel title="数据与服务" description="只检查本地显示服务，不探测 Broker、风险或执行模块。">
    <dl className="health-grid"><dt>本地只读 API</dt><dd>{state === 'loading' ? '读取中' : state === 'error' ? '读取失败' : bundle ? '可访问 · 只读' : '未接入'}</dd><dt>研究发布</dt><dd>{bundle ? availabilityLabels[bundle.research.availability] : '不可用'}</dd><dt>Broker 当前连接</dt><dd>未知 · 未执行探测</dd><dt>风险与执行状态</dt><dd>未知 · 执行功能不可用</dd></dl>
  </Panel><div className="content-grid"><Panel title="账户数据状态"><EvidenceMeta item={bundle?.dashboard.account} /></Panel><Panel title="行情数据状态"><EvidenceMeta item={bundle?.dashboard.quote} /></Panel></div>
    <Panel title="界面运行边界"><BoundaryNote>本地 API 可访问不代表 Broker 已连接，也不代表系统安全或交易已就绪。回环地址不能提供针对其他本机进程的操作系统隔离。</BoundaryNote></Panel></>;
}
