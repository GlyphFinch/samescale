export const sides = ['A', 'B'] as const
export type Side = (typeof sides)[number]
type Metric = Record<string, number>
type Conditions = Record<string, boolean>
type Arm = {
  P: number
  S: number | null
  results: number
  start_unknown: number
  evaluated_pass_claims: number
  pending_pass_claims: number
  E: number
  W: number
  F: number
  conflicts: number
  claims: Metric
  costs: Metric
  usage: Metric
  missing: Metric
  per_success: Metric | null
  p50: number | null
  p95: number | null
  ms: number | null
}
type Receipt = { checks: Conditions; manifest: string; ms: number; artifact: string }
export type Row = {
  slot: string
  status: string
  value: number | null
  conflict: boolean
  failed: string[]
  after: number[] | null
  run: {
    intent: { prompt: string }
    result: {
      claim: string
      ms: number
      usage: Metric
      events: { line: number; kind: string; exit: number | null }[]
    } | null
    receipt: Receipt | null
    output: { protected: boolean } | null
  } | null
}
export type Pair = {
  case: { key: string; negative: Receipt; positive: Receipt; verifier: string }
  A: Row
  B: Row
  change: string
  risks: string[]
  gaps: string[]
  eligibility: string
}
export type Report = {
  source: 'upload' | 'pinned_example'
  source_authenticated: false
  simulation: { matched: number; delta: number | null }
  id: string
  pin: string
  plan: {
    batch: string
    factor: string
    cli: { version: string }
    candidate_cli?: { version: string }
    suite: string
    review?: string
    parent?: string
    origins: string[]
  }
  pairs: Pair[]
  arms: Record<Side, Arm>
  eligible: number
  decision: string
  delta: number | null
  bounds: number[]
  observed: Metric
  workload_delta: Record<string, number | null>
  cost_delta_micros: Metric | null
  prior_cli?: {
    attempts: { source: string; state: string; elapsed_seconds: number }[]
    receipts: { pin: string }[]
  }
  probe?: string
  tracking?: { arm: Side; batch: string; case: string; check: string; event: string }[]
  history?: { id: string; batch: string; arms: Record<Side, Arm> }[]
}
export const labels: Record<string, string> = {
  NOT_STARTED: '未启动',
  UNRESOLVED: '待对账',
  CLI_ERROR: 'CLI 失败',
  TIMEOUT: '超时',
  TURN_UNKNOWN: '回合未知',
  NOT_VERIFIED: '未验收',
  MISMATCH: '绑定异常',
  PASS: '通过',
  FAIL: '失败',
  rescue: '挽回',
  regression: '退步',
  bothPass: '均通过',
  bothFail: '均失败',
  missing: '缺测',
  COMPARABLE: '可比',
  PARTIAL: '部分可比',
  BLOCKED: '不可比',
  unverified_source: '导入来源未认证',
  model: '缺模型回执',
  environment: '缺运行环境摘要',
  model_drift: '模型变化',
  environment_drift: '环境变化',
  receipt: '验收条件变化',
  prompt: '提示不匹配',
  cli: 'CLI 不匹配',
  task: '任务不匹配',
  verifier: '验收器不匹配',
  initial: '初始环境不匹配',
  HOLD: '保持基线',
  RECONCILE: '先核对证据',
  MORE_EVIDENCE: '证据不足以采纳',
  persistent: '持续失败',
  recovery: '本次恢复',
  recurrence: '复发',
  stable: '稳定',
  unverified: '未判',
  first_failure: '首次失败',
  '@protected': '受保护文件',
  '@claim': '声明冲突',
  agent_message: '声明或消息',
  command_execution: '命令',
  file_change: '修改',
}
export const label = (v: string) => (Object.hasOwn(labels, v) ? labels[v] : v)
export const seconds = (v?: number | null) => (v == null ? '—' : (v / 1000).toFixed(1) + ' s')
export const money = (v: Metric | null, missing = 0) =>
  !v || !Object.keys(v).length
    ? '未知'
    : Object.entries(v)
        .map(([k, n]) => k + ' ' + (n / 1e6).toFixed(6))
        .join(' · ') + (missing ? '（部分）' : '')
export function selectPair(p: Pair[]) {
  return (
    p.find((x) => x.risks.length || x.change === 'regression') ??
    p.find((x) => x.change !== 'bothPass') ??
    p[0]
  )
}
export function check(row: Row, key: string) {
  if (row.value === null) return '未判'
  return (key === '@protected' ? row.run?.output?.protected : row.run?.receipt?.checks[key])
    ? '通过'
    : '失败'
}

export function signedDelta(value: number | null, duration = false) {
  if (value == null) return '未知'
  const sign = value > 0 ? '+' : value < 0 ? '−' : ''
  if (duration && value && Math.abs(value) < 100) return sign + Math.abs(value) + ' ms'
  return sign + (duration ? seconds(Math.abs(value)) : Math.abs(value).toLocaleString('en-US'))
}
