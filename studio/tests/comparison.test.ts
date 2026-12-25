import { expect, it } from 'vitest'
import {
  signedDelta,
  check,
  money,
  seconds,
  selectPair,
  type Row,
  type Pair,
} from '../src/domain/comparison'
it('distinguishes zero from unknown and preserves partial costs', () => {
  expect(seconds(0)).toBe('0.0 s')
  expect(seconds(null)).toBe('—')
  expect(money({})).toBe('未知')
  expect(money({ 'billed/USD/x': 0 }, 1)).toContain('0.000000（部分）')
})
it('withholds individual verdicts on an unbound receipt', () => {
  expect(check({ value: null } as Row, 'one')).toBe('未判')
})
it('prioritizes protected regressions above visible gains', () => {
  const rows = [
    { risks: [], change: 'rescue' },
    { risks: ['atomic'], change: 'bothFail' },
  ] as Pair[]
  expect(selectPair(rows)).toBe(rows[1])
})

it('keeps unknown and subsecond workload deltas distinct from parity', () => {
  expect(signedDelta(null)).toBe('未知')
  expect(signedDelta(0)).toBe('0')
  expect(signedDelta(-42, true)).toBe('−42 ms')
  expect(signedDelta(1111)).toBe('+1,111')
})
