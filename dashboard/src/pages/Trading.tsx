import { BoundaryNote, Panel } from '../components/ui.js';
import { EvidenceMeta, LoadNotice } from '../components/Evidence.js';
import { useData } from '../data.js';
export function Trading() {
  const { bundle } = useData();
  return <><LoadNotice /><Panel title="Paper-only · 执行不可用"><p className="panel-copy">交易工作台仅为未来架构保留位置。显示来源的 Owner 选择不构成订单审批。</p><BoundaryNote>V0.2 无下单、批准、连接、恢复或紧急停止控制。市场观察不等于 BUY 权限，也不证明订单时效或可成交流动性。</BoundaryNote></Panel>
    <Panel title="未来流程说明"><ol className="future-stages"><li>草稿：描述拟议操作及证据要求</li><li>审查：核对范围、风险与证据</li><li>审批：独立设计的 Owner 授权边界</li><li>核对：逐项核对订单结果与账户记录</li></ol><p className="panel-copy">以上阶段均未实现。未来 Web 执行须另行架构设计及 Astra High 独立安全验收。</p></Panel>
    <div className="content-grid"><Panel title="最近获准展示的账户结果"><EvidenceMeta item={bundle?.dashboard.account} /></Panel><Panel title="最近获准展示的行情结果"><EvidenceMeta item={bundle?.dashboard.quote} /></Panel></div></>;
}
