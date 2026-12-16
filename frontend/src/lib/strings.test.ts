import { expect, it } from 'vitest'
import { describeDate } from './language'
import { strings } from './strings'

it('has every error message and check result in both languages', () => {
  expect(Object.keys(strings.hi.errors)).toEqual(Object.keys(strings.en.errors))
  expect(Object.keys(strings.hi.evidence)).toEqual(Object.keys(strings.en.evidence))
})

it('translates everything: no Hindi string is a copy of the English one', () => {
  const same = Object.entries(strings.en).filter(([key, value]) => typeof value === 'string' && value === strings.hi[key as keyof typeof strings.hi])
  expect(same).toEqual([])
})

it('describes recent dates in words', () => {
  const now = new Date('2026-12-16T10:00:00')
  expect(describeDate('2026-12-16T01:00:00', 'en', now)).toBe('Today')
  expect(describeDate('2026-12-15T23:00:00', 'en', now)).toBe('Yesterday')
  expect(describeDate('2026-11-02T10:00:00', 'en', now)).toBe('2 Nov')
  expect(describeDate('2026-12-16T01:00:00', 'hi', now)).toBe('आज')
})
