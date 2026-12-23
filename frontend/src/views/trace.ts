export interface TraceEvent {
  line: number
  turn: number
  kind: string
  state: string
  channel: string
  hint?: string
  op?: number
  action?: string
  claim?: string
  tokens?: Record<string, number>
  exit?: number
  pair?: number
  files?: number
}
export interface Observation {
  rule: string
  verdict: string
  reason: string
  refs: number[]
  intervening_edit?: number
  evidence?: string[]
  passed?: number
  collected?: number
}
export interface TraceData {
  events: TraceEvent[]
  summary: Record<string, number>
  execution: string
  source: string
  episode?: string
  version: string
  bytes: number
  format: string
  kind: string
  gaps: string[]
  order: string
  retention_days: number
  original: string
  recorded: { stop?: string; files?: number; row?: number; conflicts?: number[]; eligible?: number; total?: number; claim?: string; verifier?: string; passed?: number; required?: number }
  delivery: { verdict: string; passed?: number; required?: number; failed?: number[]; receipt?: string }
  observations: Observation[]
  review?: object
}
export interface Report { id: string; report: TraceData; expires?: string }
export interface Source { number: number; format: string; kind: string }
export interface History { items: { id: string; created: string }[]; more: boolean }

const labels: Record<string, string> = {
  assertion: '断言', permission: '权限', timeout: '超时', missing: '路径或命令缺失', syntax: '语法', dependency: '依赖加载',
  superseded_check: '该检查之后仍有测试活动，请核对最新结果。', later_edit: '识别到测试结果后又有修改。请核对声明是否覆盖最新版本。', adverse_check: '最近的测试记录失败或零收集。核对声明范围和外部检查。', test_exit_ok: '最近测试命令退出 0。需补充收集数、范围与版本绑定。',
  auto: '自动识别', session: 'Codex 会话', exec: 'Codex exec', hook: '原生 Hook', normalized: '规范轨迹', report: '历史报告', sanitized: '脱敏事件流', code_only: '仅代码',
  declared_real: '声明真实', synthetic: '合成', unknown: '未知', UNKNOWN: '未知', COMPLETED: '回合结束', STOPPED: '已停止', NOT_RUN: '未运行',
  NOT_VERIFIED: '未验证', VERIFIED_PASS: '独立通过', VERIFIED_FAIL: '独立失败', INSUFFICIENT_EVIDENCE: '证据不足', NOT_APPLICABLE: '不适用', ERROR: '绑定错误', FAIL: '不符', PASS: '一致',
  start: '回合开始', end: '回合结束', stop: '回合中断', error: '异常', command: '命令', edit: '文件变更', message: '助手消息', final: '最终答复', tool: '工具调用', return: '返回记录', wrapper: '工具包装', input: '输入', gap: '记录缺口或重复', usage: '用量',
  stream: '记录', actual: '工具', returned: '模型侧', assistant: '助手', started: '开始', updated: '更新', ok: '成功', failed: '失败', observed: '已记录', zero: '零收集信号', conflict: '状态冲突',
  inspect: '查看', test: '测试', script: '脚本', search: '查找', build: '构建', git: 'Git', other: '其他', completion: '完成声明候选', tests: '检查通过候选',
  canonical: '按调用配对，不能推断时序', open_call: '调用缺少结束记录', open_turn: '回合边界不全', turn_boundary: '回合不匹配', ordinal_gap: '序号不连续', compaction: '上下文已压缩', no_trace: '无过程记录', unpaired: '缺配对', duplicate_id: '重复调用 ID', missing_id: '缺调用 ID', changed_command: '配对参数变化', status_conflict: '状态与退出码冲突',
  R1: '完成声明', R2: '修改后验证', R3: '重复操作',
  receipt_match: '人工确认的整任务声明与同版本收据一致。', receipt_conflict: '整任务声明与同版本独立失败收据冲突。请复核失败项与验收要求。',
  scope_mismatch: '范围或版本不同，无法与整体验收对照。', reported_conflict: '历史自报通过，报告记载验收失败。需原收据复核。', reported_only: '仅有历史摘要，无法重新核验。', claim_unbound: '疑似成功声明。需核对声明范围与同一版本的独立收据。', no_claim: '未识别到可核对的声明。', invalid_binding: '请复核人工标注与源事件的对应关系。',
  order_unknown: '顺序、配对或修改范围不确定。', bound_pass: '人工绑定的修改后检查有非空通过记录。', bound_failure: '声明关联的检查未通过或收集为零。', check_unbound: '核对最后修改、检查对象和实际收集数。退出 0 无法证明整体验证通过。',
  allowed_backoff: '已注明允许退避。', deterministic_retry: '人工确认前置状态相同，两次确定性失败之间未修正。', same_command_ok: '相同命令随后成功。仅说明命令恢复，无法推断修复原因。', repeated_failure: '相同命令再次失败。需排除环境变化和暂态错误。', result_unknown: '后续命令结果不明。', missing_command: '无法比较命令参数。', recovery_unknown: '未能确认相同命令恢复。', no_retry: '缺少可比较的失败与重试记录。',
}
export const label = (key: string) => labels[key] ?? key
export function tone(e: TraceEvent) {
  if (['zero','failed','conflict'].includes(e.state) || e.kind === 'stop') return 'bad'
  if (e.state === 'ok') return e.kind === 'edit' ? 'change' : 'good'
  if (e.claim) return 'claim'
  return 'plain'
}
export function buckets(events: TraceEvent[]) {
  const step = Math.max(1, Math.ceil(events.length / 60))
  const bars = []
  for (let i = 0; i < events.length; i += step) {
    const group = events.slice(i, i + step)
    const focus = group.find(e => tone(e) === 'bad') ?? group.find(e => tone(e) !== 'plain') ?? group[0]
    bars.push({ focus, start: group[0].line, end: group[group.length-1].line })
  }
  return bars
}
