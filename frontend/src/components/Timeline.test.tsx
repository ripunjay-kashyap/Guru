import { expect, it } from 'vitest'
import { bucket, niceCeiling } from './Timeline'

const days = (n: number) => Array.from({ length: n }, (_, i) => ({ day: `d${i}`, count: 1 }))

it('keeps single days for short ranges and groups long ones into weeks', () => {
  expect(bucket(days(30))).toHaveLength(30)
  const weeks = bucket(days(90))
  expect(weeks.at(-1)).toEqual({ from: 'd83', to: 'd89', count: 7 })
  expect(weeks.reduce((sum, week) => sum + week.count, 0)).toBe(90)
})

it('rounds the top of the axis to a clean number that halves evenly enough to label', () => {
  expect([0, 3, 7, 13, 41, 180].map(niceCeiling)).toEqual([4, 4, 8, 20, 60, 200])
})
