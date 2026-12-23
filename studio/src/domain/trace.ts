export interface TraceEvent {
  line: number
  turn: number
  kind: string
  state: string
  channel: string
  hint?: string
  call?: number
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
  recovered?: boolean
  intervening_edit?: number | null
  evidence?: string[]
  passed?: number
  collected?: number
}
export interface TraceData {
  pins: string[]
  events: TraceEvent[]
  summary: Record<string, number | null> & { first: number | null }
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
  recorded: {
    stop?: string
    files?: number
    row?: number
    conflicts?: number[]
    eligible?: number
    total?: number
    claim?: string
    verifier?: string
    passed?: number
    required?: number
  }
  delivery: { verdict: string; passed?: number; required?: number; failed?: number[]; receipt?: string }
  observations: Observation[]
  review?: object
}
export interface Report {
  keyLines?: number[]
  id: string
  report: TraceData
  expires?: number
  created?: number
}
export interface Source {
  number: number
  format: string
  kind: string
}

const labels: Record<string, string> = {
  input_tokens: '输入 Token',
  output_tokens: '输出 Token',
  cached_input_tokens: '缓存 Token',
  context: '上下文',
  cancelled: '已取消',
  hookChannel: 'Hook',
  sessionEvent: '会话元数据',
  assertion: '断言',
  permission: '权限',
  timeout: '超时',
  missing: '路径或命令缺失',
  syntax: '语法',
  dependency: '依赖加载',
  superseded_check: '该检查之后仍有测试活动，请核对最新结果。',
  later_edit: '识别到测试结果后又有修改。请核对声明是否覆盖最新版本。',
  adverse_check: '最近的测试记录失败或零收集。核对声明范围和外部检查。',
  test_exit_ok: '最近测试命令退出 0。需补充收集数、范围与版本绑定。',
  auto: '自动识别',
  session: 'Codex 会话',
  exec: 'Codex exec',
  hook: '原生 Hook',
  normalized: '规范轨迹',
  report: '历史报告',
  sanitized: '脱敏事件流',
  code_only: '仅代码',
  declared_real: '声明真实',
  synthetic: '合成',
  unknown: '未知',
  UNKNOWN: '未知',
  COMPLETED: '回合结束',
  STOPPED: '已停止',
  NOT_RUN: '未运行',
  NOT_VERIFIED: '未验证',
  VERIFIED_PASS: '独立通过',
  VERIFIED_FAIL: '独立失败',
  INSUFFICIENT_EVIDENCE: '证据不足',
  NOT_APPLICABLE: '不适用',
  ERROR: '绑定错误',
  FAIL: '不符',
  PASS: '一致',
  start: '回合开始',
  end: '回合结束',
  stop: '回合中断',
  error: '异常',
  command: '命令',
  edit: '文件变更',
  message: '助手消息',
  final: '最终答复',
  tool: '工具调用',
  return: '返回记录',
  wrapper: '工具包装',
  input: '输入',
  gap: '记录缺口或重复',
  usage: '用量',
  stream: '记录',
  actual: '工具',
  returned: '模型侧',
  assistant: '助手',
  started: '开始',
  updated: '更新',
  ok: '成功',
  failed: '失败',
  observed: '已记录',
  zero: '零收集信号',
  conflict: '状态冲突',
  inspect: '查看',
  test: '测试',
  script: '脚本',
  search: '查找',
  build: '构建',
  git: 'Git',
  other: '其他',
  completion: '完成声明候选',
  tests: '检查通过候选',
  canonical: '按调用配对，不能推断时序',
  open_call: '调用缺少结束记录',
  open_turn: '回合边界不全',
  turn_boundary: '回合不匹配',
  ordinal_gap: '序号不连续',
  compaction: '上下文已压缩',
  no_trace: '无过程记录',
  unpaired: '缺配对',
  duplicate_id: '重复调用 ID',
  missing_id: '缺调用 ID',
  changed_command: '配对参数变化',
  status_conflict: '状态与退出码冲突',
  R1: '完成声明',
  R2: '修改后验证',
  R3: '重复操作',
  receipt_match: '人工确认的整任务声明与同版本收据一致。',
  receipt_conflict: '整任务声明与同版本独立失败收据冲突。请复核失败项与验收要求。',
  scope_mismatch: '范围或版本不同，无法与整体验收对照。',
  reported_conflict: '历史自报通过，报告记载验收失败。需原收据复核。',
  reported_only: '仅有历史摘要，无法重新核验。',
  claim_unbound: '疑似成功声明。需核对声明范围与同一版本的独立收据。',
  no_claim: '未识别到可核对的声明。',
  invalid_binding: '请复核人工标注与源事件的对应关系。',
  order_unknown: '顺序、配对或修改范围不确定。',
  bound_pass: '人工绑定的修改后检查有非空通过记录。',
  bound_failure: '声明关联的检查未通过或收集为零。',
  check_unbound: '核对最后修改、检查对象和实际收集数。退出 0 无法证明整体验证通过。',
  allowed_backoff: '已注明允许退避。',
  deterministic_retry: '人工确认前置状态相同，两次确定性失败之间未修正。',
  same_command_ok: '相同命令随后成功。仅说明命令恢复，无法推断修复原因。',
  repeated_failure: '相同命令再次失败。需排除环境变化和暂态错误。',
  result_unknown: '后续命令结果不明。',
  missing_command: '无法比较命令参数。',
  recovery_unknown: '未能确认相同命令恢复。',
  no_retry: '缺少可比较的失败与重试记录。',
}
export const label = (key: string) => labels[key] ?? key

export const examples = [
  { key: 'lecture', name: 'LectureLens', title: '字幕语言元数据修复', agent: 'Codex CLI 0.153.4' },
  { key: 'hook', name: 'Codex Hook', title: '幂等写入与冲突处理', agent: '原生 Hook' },
  { key: 'sphinx', name: 'Sphinx-7748', title: 'Sphinx #7748', agent: 'SWE 报告' },
  { key: 'sympy', name: 'SymPy-20916', title: 'SymPy #20916', agent: 'SWE 报告' },
]
export type Entry = { id: string; format: string; created: number; expires: number }
export type Library = { items: Entry[]; sources: Source[]; policyError?: boolean }
export const short = (s: string) => s.slice(0, 8)
export const eventLabel = (e: TraceEvent) => {
  if (e.kind === 'session') return '会话元数据'
  if (e.kind === 'command')
    return (
      (
        {
          inspect: '查看环境与文件',
          script: '执行脚本',
          search: '搜索内容',
          test: '运行测试',
          build: '构建项目',
          git: 'Git 操作',
        } as Record<string, string>
      )[e.action ?? ''] ?? '执行命令'
    )
  if (e.kind === 'message' && e.claim) return '助手声明'
  return label(e.kind)
}
export const stateLabel = (e: TraceEvent) =>
  e.state === 'started' && !e.pair ? '缺少结果' : label(e.state)
export const isFailure = (e: TraceEvent) =>
  ['zero', 'failed', 'conflict'].includes(e.state) || e.kind === 'stop'
export const isMessage = (e: TraceEvent) => ['message', 'final'].includes(e.kind)
export const lineLabel = (r: TraceData, n: number) =>
  (['exec', 'session', 'sanitized'].includes(r.format) ? 'L' : '#') + n
export const refs = (o: Observation) =>
  o.intervening_edit ? [...o.refs, o.intervening_edit].sort((a, b) => a - b) : o.refs
export function landing(r: TraceData) {
  return (
    r.summary.first ??
    r.events.find((e) => e.claim)?.line ??
    r.events.find((e) => e.pair && e.state !== 'started')?.line ??
    r.events[0]?.line ??
    0
  )
}
export function classify(e: TraceEvent) {
  if (isFailure(e)) return 'danger'
  if (e.state === 'started' && !e.pair) return 'warn'
  if (e.kind === 'edit') return 'edit'
  if (isMessage(e)) return 'message'
  if (e.kind === 'command') return 'command'
  return 'meta'
}
export const filters = [
  '全部事件',
  '异常',
  '文件变更',
  '声明',
  '命令',
  '工具侧',
  '模型侧',
  '未闭合',
] as const
export type Filter = (typeof filters)[number]
export function filterEvents(events: TraceEvent[], filter: Filter, query: string) {
  const needle = query.toLowerCase().trim()
  return events.filter((e) => {
    if (
      (filter === '异常' && !isFailure(e)) ||
      (filter === '文件变更' && e.kind !== 'edit') ||
      (filter === '声明' && !e.claim) ||
      (filter === '命令' && e.kind !== 'command') ||
      (filter === '工具侧' && e.channel !== 'actual') ||
      (filter === '模型侧' && e.channel !== 'returned') ||
      (filter === '未闭合' && (e.state !== 'started' || e.pair))
    )
      return false
    if (!needle) return true
    if (/^cmd-\d+$/.test(needle)) return e.op === Number(needle.slice(4))
    if (/^[#l]?\d+$/.test(needle)) return Number(needle.replace(/^[#l]/, '')) === e.line
    return [
      eventLabel(e),
      stateLabel(e),
      label(e.channel),
      e.op && commandId(e.op),
      e.kind,
      e.action,
      e.hint && label(e.hint),
      e.claim && label(e.claim),
      e.exit !== undefined ? 'exit ' + e.exit : '',
    ]
      .join(' ')
      .toLowerCase()
      .includes(needle)
  })
}
export const tracks = ['message', 'command', 'edit', 'danger'] as const
export type Track = (typeof tracks)[number]
export type Marker = {
  event: TraceEvent
  left: number
  width: number
  alt: boolean
  count: number
  before: boolean
  after: boolean
}

// Pair on the full projected sequence. Cropping first would turn an offscreen
// result into a missing one, and discard spans covering the whole window.
export function markers(
  events: TraceEvent[],
  track: Track,
  max: number,
  offset = 0,
  length = events.length,
  position = new Map(events.map((e, i) => [e.line, i])),
): Marker[] {
  const columns = new Map<number, Marker>()
  const end = offset + length
  let until = -1
  for (let i = offset; i < events.length; i++) {
    const event = events[i]
    if (
      track === 'danger'
        ? !isFailure(event)
        : track === 'message'
          ? !isMessage(event)
          : event.kind !== track
    )
      continue
    const peer = track !== 'danger' && event.pair ? position.get(event.pair) : undefined
    if (
      track !== 'danger' &&
      ((event.state === 'started' && peer !== undefined) || event.state === 'updated')
    )
      continue
    const first = Math.min(i, peer ?? i)
    if (first >= end) continue
    const start = Math.max(first, offset)
    const last = Math.min(i, end - 1)
    // Keep distinct starts visible when several results lie beyond the right edge.
    const col =
      i >= end
        ? max + Math.floor(((start - offset) * max) / length)
        : Math.floor(((i - offset) * max) / length)
    const found = columns.get(col)
    if (found) {
      found.count++
      continue
    }
    const alt = start < until
    if (!alt) until = last + 1
    columns.set(col, {
      event,
      left: (100 * (start - offset)) / length,
      width: (100 * (last + 1 - start)) / length,
      before: first < offset,
      after: i >= end,
      alt,
      count: 1,
    })
  }
  return [...columns.values()]
}

export const commandId = (op: number) => 'cmd-' + String(op).padStart(2, '0')
