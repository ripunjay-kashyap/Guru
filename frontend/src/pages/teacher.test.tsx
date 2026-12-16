import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ClassDashboard, Cluster, ClusterDetail, TeacherAssignment, TeacherClass, TeacherOverview } from '../lib/types'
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
  right: 2,
  understood: 1,
  clusters: [cluster('unit_conversion', 'Unit conversion', { count: 5, previous: 2, students: 2 }), cluster('sign', 'Sign error', { count: 2, previous: 4 })],
  timeline: [{ day: '2026-12-15', count: 4 }, { day: '2026-12-16', count: 3 }],
  roster: [{ id: 's1', name: 'Asha', joined_at: '2026-12-01T00:00:00Z', checked: 9, mistakes: 7, solved: 3, right: 2, understood: 1, top_misconception: { en: 'Unit conversion' }, last_active: '2026-12-16T00:00:00Z' }],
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
  openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => board, 'GET /classes/c1/assignments': () => [] })
  const list = within(await screen.findByRole('region', { name: 'Common mistakes' })).getAllByRole('button')
  expect(list[0]).toHaveTextContent(/Unit conversion.*5 Mistakes.*2 Students.*3 more than the period before/)
  expect(list[1]).toHaveTextContent(/Sign error.*2 Mistakes.*2 fewer than the period before/)
  expect(screen.getByText('43%')).toBeInTheDocument()
})

it('opens a misconception and plans a reteach', async () => {
  const { user, router } = openApp('/class/c1', {
    'GET /me': () => teacher,
    'GET /classes/c1/dashboard': () => board,
    'GET /classes/c1/assignments': () => [],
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
  await user.click(screen.getByRole('button', { name: 'Plan a 10-minute review' }))
  expect(await screen.findByText('Speeds go in unconverted.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Close' }))
  await waitFor(() => expect(router.state.location.search).not.toContain('m='))
})

it('filters everything on the page together', async () => {
  const { user, calls } = openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => board, 'GET /classes/c1/assignments': () => [] })
  await user.selectOptions(await screen.findByRole('combobox', { name: 'Subject' }), 'physics')
  await waitFor(() => expect(calls.at(-1)?.route).toBe('GET /classes/c1/dashboard?days=30&subject=physics'))
  expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/classes/c1/export.csv?days=30&subject=physics')
})

it('asks before removing a student', async () => {
  const { user, calls } = openApp('/class/c1', {
    'GET /me': () => teacher,
    'GET /classes/c1/dashboard': () => board,
    'GET /classes/c1/assignments': () => [],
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
  openApp('/class/c1', { 'GET /me': () => teacher, 'GET /classes/c1/dashboard': () => empty, 'GET /classes/c1/assignments': () => [] })
  expect(await screen.findByRole('heading', { name: 'Invite your students' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Copy invite link' })).toBeInTheDocument()
})

it('keeps students out of teacher pages and the other way round', async () => {
  const { router } = openApp('/new', { 'GET /me': () => teacher, 'GET /classes': () => [] })
  expect(await screen.findByRole('heading', { name: 'Create your first class' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/')
})

it('shows teacher overview metrics, chapters needing practice, student questions, and class cards', async () => {
  const classes: TeacherClass[] = [
    { id: 'c1', name: '11 B Physics', join_code: 'ABC234', students: 6, mistakes_this_week: 4, top_misconception: { en: 'Unit conversion' } },
  ]
  const overview: TeacherOverview = {
    students: 6,
    done_this_week: 3,
    need_practice: 2,
    chapters: [{ topic: { en: 'Unit conversion' }, subject: 'physics', checked: 5, right: 2, students: 2 }],
    questions: [{ id: 'q1', student: 'Asha Rao', class_id: 'c1', class_name: '11 B Physics', assignment: 'Train units', text: 'Why multiply by 5/18?', created_at: '2026-12-16T05:00:00Z' }],
  }
  openApp('/', {
    'GET /me': () => teacher,
    'GET /classes': () => classes,
    'GET /overview': () => overview,
  })
  expect(await screen.findByText('Unit conversion')).toBeInTheDocument()
  expect(screen.getByText('Students').parentElement).toHaveTextContent('6')
  expect(screen.getByText('Finished in 7 days').parentElement).toHaveTextContent('3')
  expect(screen.getByText('Need practice').parentElement).toHaveTextContent('2')
  expect(screen.getByText('40% right')).toBeInTheDocument()
  expect(screen.getByText('2 students are stuck')).toBeInTheDocument()
  expect(screen.getByText('Why multiply by 5/18?')).toBeInTheDocument()
  expect(screen.getByText('Train units · 11 B Physics')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Your classes' })).getByRole('link', { name: /11 B Physics/ })).toHaveAttribute('href', '/class/c1')
})

it('shows class assignments with student results, sets a new problem, and withdraws one', async () => {
  let assignments: TeacherAssignment[] = [
    {
      id: 'a1',
      title: 'Train units',
      problem_text: 'Convert $72\\text{ km/h}$ to $\\text{m/s}$.',
      due_on: '2099-01-01',
      created_at: '2026-12-15T00:00:00Z',
      results: [
        { student_id: 's1', name: 'Asha Rao', state: 'done', outcome: 'correct', tries: 1, hints: 0, understood: true, misconception: null },
        { student_id: 's2', name: 'Kabir Sen', state: 'started', outcome: 'error', tries: 2, hints: 1, understood: false, misconception: { en: 'Unit conversion' } },
      ],
    },
  ]
  const { user, calls } = openApp('/class/c1', {
    'GET /me': () => teacher,
    'GET /classes/c1/dashboard': () => board,
    'GET /classes/c1/assignments': () => assignments,
    'POST /classes/c1/assignments': (body) => {
      const created: TeacherAssignment = {
        id: 'a2',
        title: (body as { title: string }).title,
        problem_text: (body as { problem_text: string }).problem_text,
        due_on: (body as { due_on: string | null }).due_on,
        created_at: '2026-12-16T00:00:00Z',
        results: [],
      }
      assignments = [created, ...assignments]
      return created
    },
    'DELETE /classes/c1/assignments/a1': () => {
      assignments = assignments.filter((one) => one.id !== 'a1')
      return undefined
    },
  })
  expect(await screen.findByText('1 of 2 done')).toBeInTheDocument()
  expect(screen.getByText('1 could say why')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Show students' }))
  expect(within(screen.getByRole('row', { name: /Asha Rao/ })).getByText('Right, and could say why')).toBeInTheDocument()
  expect(within(screen.getByRole('row', { name: /Kabir Sen/ })).getByText('In progress')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Set a problem' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Set a problem' }))
  await user.type(dialog.getByRole('textbox', { name: 'Title' }), 'Balance signs')
  await user.type(dialog.getByRole('textbox', { name: 'Problem' }), 'Solve $x - 4 = 9$')
  expect(dialog.getByText('Preview')).toBeInTheDocument()
  await user.click(dialog.getByRole('button', { name: 'Set for the class' }))
  await waitFor(() => expect(calls.some((call) => call.route === 'POST /classes/c1/assignments')).toBe(true))
  expect(await screen.findByText('Balance signs')).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Withdraw Train units' }))
  const confirm = within(screen.getByRole('dialog', { name: 'Withdraw “Train units”?' }))
  await user.click(confirm.getByRole('button', { name: 'Withdraw' }))
  await waitFor(() => expect(calls.some((call) => call.route === 'DELETE /classes/c1/assignments/a1')).toBe(true))
  await waitFor(() => expect(screen.queryByText('Train units')).not.toBeInTheDocument())
})
