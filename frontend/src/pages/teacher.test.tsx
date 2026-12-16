import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ClassDashboard, Cluster, ClusterDetail } from '../lib/types'
import { openApp, teacher } from '../test-utils'

const cluster = (slug: string, name: string, changes: Partial<Cluster>): Cluster => ({
  misconception: { slug, name: { en: name }, description: { en: `About ${name}` } },
  count: 1,
  previous: 0,
  students: 1,
  solved: 0,
  verified: 1,
  topics: [{ topic: { en: 'Motion' }, count: 1 }],
  ...changes,
})

const board: ClassDashboard = {
  id: 'c1',
  name: '11 B',
  join_code: 'ABC234',
  checked: 9,
  mistakes: 7,
  active_students: 2,
  solved_after_mistake: 3,
  clusters: [cluster('unit_conversion', 'Unit conversion', { count: 5, previous: 2, students: 2 }), cluster('sign', 'Sign error', { count: 2, previous: 4 })],
  timeline: [{ day: '2026-12-15', count: 4 }, { day: '2026-12-16', count: 3 }],
  roster: [{ id: 's1', name: 'Asha', joined_at: '2026-12-01T00:00:00Z', checked: 9, mistakes: 7, solved: 3, top_misconception: { en: 'Unit conversion' }, last_active: '2026-12-16T00:00:00Z' }],
}

const detail: ClusterDetail = {
  misconception: cluster('unit_conversion', 'Unit conversion', {}).misconception,
  count: 5,
  examples: [
    { id: 'm1', student: 'Asha', problem_text: 'A car moves at 72 km/h', steps: ['u = 72', 'v = 0'], error_step: 1, summary: { en: 'Used km/h as m/s.' }, topic: { en: 'Motion' }, verified: true, solved: true, created_at: '2026-12-16T00:00:00Z' },
  ],
  reteach: null,
}

it('shows misconceptions with counts, most common first', async () => {
  openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => board })
  const list = within(await screen.findByRole('region', { name: 'Misconceptions' })).getAllByRole('button')
  expect(list[0]).toHaveTextContent(/Unit conversion.*5 Mistakes.*2 Students.*3 more than the period before/)
  expect(list[1]).toHaveTextContent(/Sign error.*2 Mistakes.*2 fewer than the period before/)
  expect(screen.getByText('43%')).toBeInTheDocument()
})

it('opens a misconception and plans a reteach', async () => {
  const { user, router } = openApp('/class/c1', {
    'GET /me': () => teacher,
    'GET /classes/c1/dashboard': () => board,
    'GET /classes/c1/clusters/unit_conversion': () => detail,
    'POST /classes/c1/clusters/unit_conversion/reteach': () => ({
      insight: 'Speeds go in unconverted.',
      likely_cause: 'Units are dropped early.',
      activity: ['Write units', 'Convert', 'Compare'],
      quick_checks: [{ question: 'Convert 36 km/h', answer: '10 m/s' }],
      mistake_count: 5,
      created_at: '2026-12-16T00:00:00Z',
    }),
  })
  await user.click(await screen.findByRole('button', { name: /Unit conversion/ }))
  expect(await screen.findByText('Used km/h as m/s.')).toBeInTheDocument()
  expect(router.state.location.search).toContain('m=unit_conversion')
  await user.click(screen.getByRole('button', { name: 'Plan a 10-minute reteach' }))
  expect(await screen.findByText('Speeds go in unconverted.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Close' }))
  await waitFor(() => expect(router.state.location.search).not.toContain('m='))
})

it('filters everything on the page together', async () => {
  const { user, calls } = openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => board })
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Subject' }), 'physics')
  await waitFor(() => expect(calls.at(-1)?.route).toBe('GET /classes/c1/dashboard?days=30&subject=physics'))
  expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/classes/c1/export.csv?days=30&subject=physics')
})

it('asks before removing a student', async () => {
  const { user, calls } = openApp('/class/c1', {
    'GET /me': () => teacher,
    'GET /classes/c1/dashboard': () => board,
    'DELETE /classes/c1/students/s1': () => undefined,
  })
  await user.click(await screen.findByRole('button', { name: 'Remove Asha' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Remove Asha from the class?' }))
  expect(calls.some((call) => call.route.startsWith('DELETE'))).toBe(false)
  await user.click(dialog.getByRole('button', { name: 'Remove' }))
  await waitFor(() => expect(calls.some((call) => call.route === 'DELETE /classes/c1/students/s1')).toBe(true))
})

it('guides a teacher with a new class to invite students', async () => {
  const empty = { ...board, checked: 0, mistakes: 0, clusters: [], roster: [], timeline: [] }
  openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => empty })
  expect(await screen.findByRole('heading', { name: 'Invite your students' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Copy invite link' })).toBeInTheDocument()
})

it('keeps students out of teacher pages and the other way round', async () => {
  const { router } = openApp('/new', { 'GET /me': () => teacher, 'GET /classes': () => [] })
  expect(await screen.findByRole('heading', { name: 'Create your first class' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/')
})

it('toggles sample data on the teacher dashboard with chapters, queries, class cards, and sidebar banners/DPs', async () => {
  const { user } = openApp('/', { 'GET /me': () => teacher, 'GET /classes': () => [] })
  const aside = screen.getByRole('complementary', { name: 'Clover' })
  expect(within(aside).queryByRole('button', { name: 'Create a class' })).not.toBeInTheDocument()
  expect(await within(screen.getByRole('main')).findByRole('button', { name: 'Create a class' })).toBeInTheDocument()
  const toggle = await screen.findByRole('switch', { name: 'Sample Data' })
  await user.click(toggle)
  expect(await screen.findByText('Quadratic Equations')).toBeInTheDocument()
  expect(screen.getByText('Asha Rao')).toBeInTheDocument()
  const classesSection = screen.getByRole('region', { name: 'Your classes' })
  expect(within(classesSection).getByText('MTH10B')).toBeInTheDocument()
  expect(within(classesSection).getByText('34 students')).toBeInTheDocument()
  expect(within(aside).getByText('Class 10-B: Mathematics')).toBeInTheDocument()
  await user.click(within(aside).getByRole('button', { name: 'Collapse sidebar' }))
  expect(within(aside).getByRole('link', { name: 'Class 10-B: Mathematics' })).toBeInTheDocument()
})
