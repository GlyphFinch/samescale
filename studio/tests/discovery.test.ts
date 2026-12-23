import { it, expect } from 'vitest'
import { eligible, type Run } from '../src/domain/discovery'
const sample = (category: string, ...states: string[]) =>
  ({ history: states.map((state, i) => ({ category, state, seq: i + 1 })) }) as Run
it('splits by the latest review and preserves controls', () => {
  const a = sample('environment', 'confirm'),
    b = sample('tool', 'confirm'),
    c = sample('tool', 'control')
  expect(eligible([a, b, c], 'environment')).toEqual([a, c])
  expect(eligible([a, b, c], '')).toEqual([a, b, c])
})
it('rejects disputed, missing, rejected and pending cases even after a confirmation', () => {
  for (const state of ['dispute', 'missing', 'reject', 'reset'])
    expect(eligible([sample('unknown', 'confirm', state), sample('unknown')], '')).toEqual([])
})
