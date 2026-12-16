import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { ClassDashboard, Me, ReadyProblem } from '../lib/types'
import { fail, openApp, student, worksheet } from '../test-utils'

const guest: Me = { ...student, name: 'Guest student', guest: true, classes: [{ id: 'c1', name: 'Example class', teacher: 'Guest teacher' }] }
const guestTeacher: Me = { ...guest, id: 't1', name: 'Guest teacher', role: 'teacher', classes: [] }
const problems: ReadyProblem[] = [
  { id: 'ball', title: { en: 'A perfect answer. Is it yours?', hi: 'एकदम सही उत्तर' }, problem_text: 'A ball is thrown up at 20 m/s.', outcome: 'correct' },
  { id: 'train', title: { en: 'A train, and its units', hi: 'रेलगाड़ी' }, problem_text: 'A train moves at 72 km/h.', outcome: 'error' },
]
const empty = { worksheets: [], has_more: false, checked: 0, solved: 0, topics: [], patterns: [] }
const dashboard: ClassDashboard = {
  id: 'c1', name: 'Example class', join_code: 'ABC234', checked: 8, mistakes: 3, active_students: 2, solved_after_mistake: 1, right: 5, understood: 2,
  clusters: [], timeline: [],
  roster: [{ id: 's1', name: 'Guest student', joined_at: '2026-12-16T00:00:00Z', checked: 4, mistakes: 1, solved: 0, right: 3, understood: 1, top_misconception: null, last_active: null }],
}

it('starts from the first page with one press, and opens an example', async () => {
  const { user, calls, router } = openApp('/', {
    'GET /me': () => null,
    'POST /auth/guest': () => guest,
    'GET /assignments': () => [],
    'GET /worksheets': () => empty,
    'GET /examples': () => problems,
    'POST /examples/train': () => worksheet({ example: true }),
    'GET /worksheets/w1': () => worksheet({ example: true }),
  })
  await user.click(await screen.findByRole('button', { name: 'Try it now, no account' }))
  const list = within(await screen.findByRole('region', { name: 'Ready examples' }))
  expect(calls.find((call) => call.route === 'POST /auth/guest')?.body).toEqual({ language: 'en' })
  expect(screen.getByText('You are trying Guru as a guest student.')).toBeInTheDocument()
  await user.click(await list.findByRole('button', { name: /A train, and its units/ }))
  expect(await screen.findByText(/^Example · /)).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/p/w1')
})

it('says so when a guest visit cannot start', async () => {
  const { user } = openApp('/', { 'GET /me': () => null, 'POST /auth/guest': () => fail(429, 'slow_down') })
  await user.click(await screen.findByRole('button', { name: 'Try it now, no account' }))
  expect(await screen.findByText(/That was a lot in a short time/)).toBeInTheDocument()
})

it('switches to the teacher, opens the example class, and back', async () => {
  let side = guest
  const { user, router } = openApp('/p/w1', {
    'GET /me': () => side,
    'GET /worksheets/w1': () => worksheet(),
    'GET /assignments': () => [],
    'GET /worksheets': () => empty,
    'GET /examples': () => problems,
    'POST /auth/guest/switch': () => (side = side.role === 'student' ? guestTeacher : guest),
    'GET /classes': () => [{ id: 'c1', name: 'Example class', join_code: 'ABC234', students: 1, mistakes_this_week: 3, top_misconception: null }],
    'GET /overview': () => ({ students: 2, done_this_week: 1, need_practice: 1, chapters: [], questions: [] }),
    'GET /classes/c1/dashboard': () => dashboard,
    'GET /classes/c1/assignments': () => [],
  })
  await user.click(await screen.findByRole('radio', { name: 'Teacher' }))
  const classCard = await within(screen.getByRole('main')).findByRole('link', { name: /Example class/ })
  expect(router.state.location.pathname).toBe('/')
  await user.click(classCard)
  expect(await screen.findByRole('heading', { name: 'Example class' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/class/c1')
  expect(screen.getByText('Could also say why').parentElement).toHaveTextContent('2of 5')
  expect(within(screen.getByRole('row', { name: /Guest student/ })).getByText('1 of 3')).toBeInTheDocument()
  await user.click(screen.getByRole('radio', { name: 'Student' }))
  expect(await screen.findByRole('region', { name: 'Ready examples' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/')
})

it('offers examples to someone who has not checked anything, without a guest bar', async () => {
  openApp('/', { 'GET /me': () => student, 'GET /worksheets': () => empty, 'GET /examples': () => problems })
  expect(await screen.findByRole('region', { name: 'Ready examples' })).toBeInTheDocument()
  expect(screen.queryByText(/You are trying Guru/)).not.toBeInTheDocument()
})

it('keeps the explanation back while the similar problem is there to teach it', async () => {
  const waiting = { kind: 'twin', status: 'preparing' } as const
  openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => worksheet({ board: waiting }) })
  expect(await screen.findByText('A term kept its old sign')).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByText(/Crossing the equals sign/)).not.toBeInTheDocument())
})
