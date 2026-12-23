import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import TraceDetail from '@/views/TraceDetail.vue'
import { buckets, type TraceData, type TraceEvent } from '@/views/trace'

const events: TraceEvent[] = Array.from({length: 130}, (_, i) => ({
  line: i + 1, turn: 1, kind: 'command', state: i === 70 ? 'failed' : 'ok', channel: 'actual',
}))
const data: TraceData = {
  events, source:'a'.repeat(64), format:'exec', execution:'COMPLETED', original:'NOT_VERIFIED',
  version:'example', order:'source', kind:'synthetic', bytes:1024, gaps:[], retention_days:30,
  delivery:{verdict:'NOT_VERIFIED'}, recorded:{}, summary:{ first:71, last:130 },
  observations:[{rule:'R3', reason:'same_command_ok', verdict:'INSUFFICIENT_EVIDENCE', refs:[71,72]}],
}
describe('private trace diagnosis', () => {
  it('keeps the failure visible inside a group and jumps across filtered pages', async () => {
    expect(buckets(events).find(x => x.focus.line === 71)?.start).toBe(70)
    const scroll = vi.fn()
    const original = HTMLElement.prototype.scrollIntoView
    HTMLElement.prototype.scrollIntoView = scroll
    const page = mount(TraceDetail,{props:{data}, attachTo: document.body})
    try {
      await page.findAll('.filters button')[1].trigger('click')
      expect(page.findAll('.row')).toHaveLength(1)
      await page.get('.finding button').trigger('click')
      expect(page.get('.row.selected').attributes('id')).toBe('event-71')
      expect(page.text()).toContain('未验证')
      expect(page.text()).toContain('证据不足')
    } finally { page.unmount(); HTMLElement.prototype.scrollIntoView = original }
  })
  it('keeps a historical conflict separate from a new receipt', () => {
    const page = mount(TraceDetail,{props:{data:{...data,events:[],recorded:{row:2, conflicts:[2], claim:'PASS',verifier:'FAIL'},observations:[]}}})
    expect(page.text()).toContain('自报 PASS')
    expect(page.text()).toContain('未验证')
    expect(page.find('.timeline').exists()).toBe(false)
  })
})
