import { expect, it } from 'vitest'
import type { StudentAssignment } from './types'
import { byDueDate, count, today } from './assignments'

const item = (changes: Partial<StudentAssignment>): StudentAssignment => ({
  id: 'a1',
  class_id: 'c1',
  title: 'Test',
  problem_text: 'x + 1 = 2',
  due_on: null,
  created_at: '2026-12-10T00:00:00Z',
  state: 'todo',
  worksheet_id: null,
  done_at: null,
  ...changes,
})

it('formats local calendar dates as YYYY-MM-DD', () => {
  expect(today(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  expect(today(new Date(2026, 11, 16, 8, 0))).toBe('2026-12-16')
})

it('counts all, open, due today, overdue, and done in the last 7 days', () => {
  const now = new Date(2026, 11, 16, 12, 0)
  const items: StudentAssignment[] = [
    item({ id: 'due-today', due_on: '2026-12-16', state: 'todo' }),
    item({ id: 'overdue', due_on: '2026-12-15', state: 'started' }),
    item({ id: 'later', due_on: '2026-12-20', state: 'explain' }),
    item({ id: 'no-date', due_on: null, state: 'todo' }),
    item({ id: 'done-recent', due_on: '2026-12-16', state: 'done', done_at: '2026-12-10T12:00:00' }),
    item({ id: 'done-old', due_on: '2026-12-01', state: 'done', done_at: '2026-12-09T11:59:59' }),
  ]

  expect(count(items, now)).toEqual({
    all: 6,
    open: 4,
    dueToday: 1,
    overdue: 1,
    doneThisWeek: 1,
  })
})

it('orders assignments by due date first, then undated by created_at', () => {
  const list = [
    item({ id: 'no-date-late', due_on: null, created_at: '2026-12-12T00:00:00Z' }),
    item({ id: 'due-later', due_on: '2026-12-20', created_at: '2026-12-09T00:00:00Z' }),
    item({ id: 'due-sooner', due_on: '2026-12-16', created_at: '2026-12-11T00:00:00Z' }),
    item({ id: 'no-date-early', due_on: null, created_at: '2026-12-10T00:00:00Z' }),
  ]
  expect(list.sort(byDueDate).map((entry) => entry.id)).toEqual(['due-sooner', 'due-later', 'no-date-early', 'no-date-late'])
})
