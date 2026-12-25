export type Status = 'hit' | 'clear' | 'unknown'
export interface Decision {
  seq: number
  state: string
  category: string
}
export interface Run {
  key: string
  report: string
  source: string
  format: string
  row?: number
  state: Status
  refs: number[]
  outcome: string
  recoveries: number[][]
  gaps: string[]
  receipt?: string
  details: { claim?: string; verifier?: string; required?: number; passed?: number }
  history: Decision[]
}
export interface Group {
  patterns: {
    action: string
    exit: string
    runs: Record<string, number[]>
    count: number
    recovered: number
  }[]
  id: string
  title: string
  scope: string[]
  rule: string
  hits: number
  count: number
  unknown: number
  rows: Run[]
  matrix: Record<Status, Record<string, number>>
}
export interface Board {
  revision: string
  snapshot: string
  total: number
  excluded: { key: string; reason: string }[]
  groups: Group[]
  suites: { id: string; rule: string; count: number }[]
}
export interface Suite {
  id: string
  rule: string
  cases: {
    id: string
    report: string
    input: unknown
    synthetic: boolean
    expected: { state: Status; refs: number[] }
  }[]
}
export const statusNames = { hit: '命中', clear: '对照', unknown: '未判' }
export const decisions: Record<string, string> = {
  confirm: '已确认',
  control: '已选对照',
  abstain: '未判控制',
  reject: '已驳回',
  dispute: '有争议',
  missing: '缺证',
  reset: '待复核',
}
export const categories: Record<string, string> = {
  unknown: '未分类',
  reporting: '报告表述',
  verification: '验证范围',
  environment: '运行环境',
  tool: '工具操作',
  other: '其他',
}
export const latest = (r: Run) => r.history.at(-1)
export function eligible(rows: Run[], category: string) {
  return rows.filter((r) => {
    const d = latest(r)
    return (
      d &&
      ['control', 'abstain', 'confirm'].includes(d.state) &&
      (!category || category === d.category || d.state !== 'confirm')
    )
  })
}
export function exportSuite(p: Suite, sourceOnly: boolean) {
  const data = sourceOnly
    ? { suite: p.id, rule: p.rule, cases: p.cases.map(({ id, input }) => ({ id, input })) }
    : p
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }))
  a.download = (sourceOnly ? 'inputs-' : 'suite-') + p.id.slice(0, 12) + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 3000)
}
