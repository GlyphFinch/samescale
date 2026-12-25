import { describe, expect, test } from 'vitest'
import { mount } from '@vue/test-utils'
import { readFileSync } from 'node:fs'
import {
  filterEvents,
  landing,
  isFailure,
  lineLabel,
  markers,
  refs,
  type TraceData,
  type TraceEvent,
} from '../src/domain/trace'
import Activity from '../src/components/Activity.vue'
import Inspector from '../src/components/Inspector.vue'

const events: TraceEvent[] = [
  { line: 1, turn: 0, kind: 'session', channel: 'stream', state: 'observed' },
  { line: 5, turn: 1, kind: 'command', channel: 'actual', op: 1, state: 'started', pair: 10 },
  { line: 10, turn: 1, kind: 'command', channel: 'actual', op: 1, state: 'failed', pair: 5, exit: 1 },
  { line: 13, turn: 1, kind: 'edit', channel: 'actual', state: 'ok' },
  { line: 18, turn: 1, kind: 'command', channel: 'actual', op: 1, state: 'ok' },
  { line: 25, turn: 1, kind: 'final', channel: 'assistant', claim: 'completion', state: 'observed' },
]
const recovery = {
  rule: 'R3',
  reason: 'same_command_ok',
  refs: [10, 18],
  intervening_edit: 13,
  recovered: true,
  verdict: 'INSUFFICIENT_EVIDENCE',
}
const report = {
  events,
  summary: { first: 10 },
  observations: [recovery],
  format: 'session',
  delivery: { verdict: 'NOT_VERIFIED' },
  gaps: [],
} as unknown as TraceData
describe('source coordinates', () => {
  test('keeps lines across omitted records', () => {
    expect(landing(report)).toBe(10)
    expect(lineLabel(report, 10)).toBe('L10')
    expect(lineLabel({ ...report, format: 'normalized' }, 10)).toBe('#10')
    expect(refs(recovery)).toEqual([10, 13, 18])
    expect(recovery.refs).toEqual([10, 18])
  })
  test('maps paired ranges by visible position, not line number', () => {
    const ranges = markers(events, 'command', 320)
    expect(ranges.map((m) => m.event.line)).toEqual([10, 18])
    expect(ranges[0].width).toBeCloseTo((100 * 2) / 6)
    expect(ranges[0].left).toBeCloseTo(100 / 6)
    expect(markers(events.slice(2), 'command', 320)[0].left).toBe(0)
  })
  test('opens a claim in the absence of failures', () => {
    expect(landing({ ...report, summary: { first: null } })).toBe(25)
  })
  test('bounded overview preserves counts', () => {
    const many = Array.from({ length: 50000 }, (_, i) => ({ ...events[4], line: i + 1 }))
    const marks = markers(many, 'command', 320)
    expect(marks).toHaveLength(320)
    expect(marks.reduce((sum, m) => sum + m.count, 0)).toBe(50000)
  })
  test('chart cursor and anomaly traversal', async () => {
    const wrapper = mount(Activity, { props: { report, line: 10 } })
    expect(wrapper.find('.cursor').attributes('style')).toContain('41.66')
    await wrapper.get('[aria-label="下一处异常"]').trigger('click')
    expect(wrapper.emitted('select')).toEqual([[10]])
  })
  test('receipt and recovery remain independent', async () => {
    const wrapper = mount(Inspector, { props: { report, line: 10 } })
    expect(wrapper.text()).toContain('L13修改')
    await wrapper.findAll('.chain button')[2].trigger('click')
    expect(wrapper.emitted('select')).toEqual([[18]])
    await wrapper.findAll('.tabs button')[1].trigger('click')
    expect(wrapper.text()).toContain('未验证')
    expect(wrapper.text()).toContain('命令已恢复')
  })
})
describe('filters', () => {
  test.each([
    ['异常', '', [10]],
    ['全部事件', 'cmd-01', [5, 10, 18]],
    ['全部事件', 'L13', [13]],
    ['声明', '', [25]],
    ['命令', 'Exit 1', [10]],
    ['文件变更', '不存在', []],
    ['工具侧', '', [5, 10, 13, 18]],
    ['模型侧', '', []],
  ] as const)('%s query %s', (filter, q, lines) => {
    expect(filterEvents(events, filter, q).map((e) => e.line)).toEqual(lines)
  })
  test('exact operation number stays distinct from a longer id', () => {
    expect(filterEvents([...events, { ...events[1], op: 100 }], '命令', 'cmd-10')).toEqual([])
  })
  test('unpaired start and paired start stay distinct', () => {
    const open = { ...events[1], line: 27, pair: undefined }
    expect(filterEvents([...events, open], '未闭合', '')).toEqual([open])
    expect(isFailure(open)).toBe(false)
    for (const state of ['zero', 'conflict', 'failed']) expect(isFailure({ ...open, state })).toBe(true)
  })
})
test('DESIGN.md normative light colors match executable design tokens', () => {
  const md = readFileSync('DESIGN.md', 'utf8')
  const css = readFileSync('src/design/system.css', 'utf8')
    .split('[data-theme')[0]
    .replace(/\s/g, '')
    .toLowerCase()
  const tokens = [...md.matchAll(/^  ([a-z-]+): "(#[a-f\d]{6})"/gim)]
  expect(tokens.length).toBeGreaterThan(14)
  for (const [, name, color] of tokens) expect(css).toContain('--' + name + ':' + color.toLowerCase())
})
