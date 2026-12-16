import { cleanup, screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { StudentAssignment, Turn } from '../lib/types'
import { today } from '../lib/assignments'
import { fail, openApp, student, worksheet } from '../test-utils'

const turn = (changes: Partial<Turn>): Turn => ({ id: crypto.randomUUID(), kind: 'hint', text: { en: 'x' }, meta: {}, created_at: '2026-12-16T05:00:00Z', ...changes })

it('signs up a student with the code from an invite link', async () => {
  const { user, calls } = openApp('/join/ABC234', {
    'GET /me': () => null,
    'POST /auth/signup': () => student,
    'GET /worksheets': () => ({ worksheets: [], has_more: false, checked: 0, solved: 0, topics: [], patterns: [] }),
    'GET /examples': () => [],
  })
  expect(await screen.findByRole('textbox', { name: 'Class code' })).toHaveValue('ABC234')
  await user.click(screen.getByRole('button', { name: 'Create account' }))
  expect(screen.getByText('Enter your name.')).toBeInTheDocument()
  await user.type(screen.getByRole('textbox', { name: 'Name' }), 'Asha Rao')
  await user.type(screen.getByRole('textbox', { name: 'Email' }), 'asha@example.com')
  await user.type(screen.getByLabelText('Password'), 'long enough')
  await user.click(screen.getByRole('button', { name: 'Create account' }))
  expect(await screen.findByText('Nothing checked yet')).toBeInTheDocument()
  expect(calls.find((call) => call.route === 'POST /auth/signup')?.body).toMatchObject({ role: 'student', join_code: 'ABC234' })
})

it('explains a wrong password', async () => {
  const { user } = openApp('/signin', { 'GET /me': () => null, 'POST /auth/signin': () => fail(401, 'wrong_credentials') })
  await user.type(await screen.findByRole('textbox', { name: 'Email' }), 'asha@example.com')
  await user.type(screen.getByLabelText('Password'), 'nope')
  await user.click(within(screen.getByRole('main')).getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('That email and password do not match.')
})

it('sends signed-out visitors to sign in, then back to where they were going', async () => {
  let me: typeof student | null = null
  const { user, router } = openApp('/new', {
    'GET /me': () => me,
    'POST /auth/signin': () => (me = student),
  })
  await user.type(await screen.findByRole('textbox', { name: 'Email' }), 'asha@example.com')
  await user.type(screen.getByLabelText('Password'), 'long enough')
  await user.click(within(screen.getByRole('main')).getByRole('button', { name: 'Sign in' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/new'))
})

it('checks a typed problem without a confirmation step', async () => {
  const typed = worksheet({ status: 'review', steps: [{ text: 'x = -1', unsure: false, mark: null, evidence: [] }] })
  const { user, calls } = openApp('/new', {
    'GET /me': () => student,
    'POST /worksheets': () => typed,
    'POST /worksheets/w1/check': () => worksheet(),
    'GET /worksheets/w1': () => worksheet(),
  })
  await user.click(await screen.findByRole('button', { name: 'Check my working' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Add a photo of the problem, or type it.')
  for (const radio of screen.getAllByRole('radio', { name: 'Type' })) await user.click(radio)
  await user.type(screen.getByRole('textbox', { name: 'The problem' }), 'Solve 2(x-3) = 5x + 9')
  await user.click(screen.getByRole('button', { name: 'Check my working' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Add your working.')
  await user.type(screen.getByRole('textbox', { name: 'Your working' }), 'x = -1')
  await user.click(screen.getByRole('button', { name: 'Check my working' }))
  expect(await screen.findByText('A term kept its old sign')).toBeInTheDocument()
  expect(calls.map((call) => call.route)).toContain('POST /worksheets/w1/check')
})

it('lets a student correct what was read before it is checked', async () => {
  const read = worksheet({
    status: 'review',
    steps: [
      { text: '$2x - 6 = 5x + 9$', unsure: false, mark: null, evidence: [] },
      { text: '$x = 1$', unsure: true, mark: null, evidence: [] },
    ],
  })
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => read,
    'POST /worksheets/w1/check': () => worksheet({ status: 'checking', stage: 'translating' }),
  })
  const second = await screen.findByRole('textbox', { name: 'Line 2' })
  expect(second).toHaveAccessibleDescription('Hard to read. Please check this line.')
  await user.clear(second)
  await user.type(second, '$x = -1${Enter}done')
  expect(screen.queryByText('Hard to read. Please check this line.')).not.toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Line 3' })).toHaveFocus()
  await user.click(screen.getByRole('button', { name: 'Check my working' }))
  await waitFor(() => expect(calls.some((call) => call.route.endsWith('/check'))).toBe(true))
  expect(calls.find((call) => call.route.endsWith('/check'))?.body).toMatchObject({ steps: ['$2x - 6 = 5x + 9$', '$x = -1$', 'done'] })
  expect(await screen.findByText('Reading your steps')).toBeInTheDocument()
})

it('marks the first wrong line and explains how it was checked', async () => {
  const { user } = openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => worksheet() })
  const lines = within(await screen.findByRole('list', { name: 'Your working' })).getAllByRole('button')
  expect(lines.map((line) => line.textContent)).toEqual([
    expect.stringContaining('Line 1: Correct'),
    expect.stringContaining('Line 2: First mistake'),
    expect.stringContaining('Line 3: Follows from the mistake above'),
  ])
  await user.click(lines[1] as HTMLElement)
  expect(screen.getByText(/does not fit the problem/)).toBeVisible()
})

it('keeps the solution closed until it is unlocked, then shows it', async () => {
  let state = worksheet({ hints_used: 3 })
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => state,
    'POST /worksheets/w1/hints': () => (state = worksheet({ hints_used: 4, can_reveal: true, turns: [turn({ text: { en: 'Flip it.' }, meta: { level: 4 } })] })),
    'POST /worksheets/w1/reveal': () =>
      (state = worksheet({
        status: 'revealed',
        can_reveal: true,
        answers: [{ symbol: 'x', name: 'x', latex: ['-5'], unit: '' }],
        solution: { steps: [{ en: 'Collect the terms.' }], takeaway: { en: 'Signs flip.' } },
      })),
  })
  expect(await screen.findByRole('button', { name: 'Show solution' })).toBeDisabled()
  expect(screen.getByText('Opens after 3 more tries, or 1 more hint.')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Show hint 4 of 4' }))
  expect(await screen.findByText('Flip it.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'All hints shown' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Show solution' }))
  expect(await screen.findByText('Collect the terms.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Practise this skill' })).toBeEnabled()
})

it('keeps what was typed when the tutor is busy', async () => {
  let busy = true
  const solved = worksheet({ turns: [turn({ kind: 'attempt', text: { en: 'x = 4' } }), turn({ kind: 'feedback', text: { en: 'Look at the sign.' }, meta: { verdict: 'wrong', verified: true, counted: true } })], attempts: 1 })
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet(),
    'POST /worksheets/w1/attempts': () => (busy ? fail(503, 'ai_busy') : solved),
  })
  const box = await screen.findByRole('textbox', { name: 'Your next step or answer' })
  await user.type(box, 'x = 4{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('The tutor is very busy right now.')
  expect(box).toHaveValue('x = 4')
  busy = false
  await user.click(screen.getByRole('button', { name: 'Check this' }))
  expect(await screen.findByText('Not yet')).toBeInTheDocument()
  expect(screen.getByText('1 of 3 tries')).toBeInTheDocument()
  expect(box).toHaveValue('')
})

it('switches explanations to Hindi at once', async () => {
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet(),
    'PATCH /me': () => ({ ...student, language: 'hi' }),
  })
  await screen.findByText('A term kept its old sign')
  await user.click(screen.getByRole('radio', { name: 'हिं' }))
  expect(screen.getByText('पद का चिह्न नहीं बदला')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'हल दिखाएँ' })).toBeInTheDocument()
  expect(document.documentElement.lang).toBe('hi')
  expect(calls.at(-1)?.body).toEqual({ language: 'hi' })
})

it('offers a retry only when trying again could help', async () => {
  let failed = worksheet({ status: 'failed', error_code: 'ai_busy', failed_phase: 'checking' })
  const first = openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => failed, 'POST /worksheets/w1/retry': () => worksheet() })
  await first.user.click(await screen.findByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('A term kept its old sign')).toBeInTheDocument()

  failed = worksheet({ id: 'w2', status: 'failed', error_code: 'not_a_problem', failed_phase: 'reading', problem_text: '' })
  openApp('/p/w2', { 'GET /me': () => student, 'GET /worksheets/w2': () => failed })
  expect(await screen.findByText(/does not look like a maths or physics problem/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
})

it('offers a compact language toggle in the narrow sidebar', async () => {
  window.innerWidth = 1024
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet(),
    'PATCH /me': () => ({ ...student, language: 'hi' }),
  })
  await screen.findByText('A term kept its old sign')
  expect(screen.queryByRole('radio', { name: 'हिं' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Language: हिं' }))
  expect(screen.getByText('पद का चिह्न नहीं बदला')).toBeInTheDocument()
  expect(document.documentElement.lang).toBe('hi')
  expect(calls.at(-1)?.body).toEqual({ language: 'hi' })
})

it('shows assignment counts on the student dashboard and opens an assignment', async () => {
  const day = today()
  const enrolled = { ...student, classes: [{ id: 'c1', name: '10-B Maths', teacher: 'Meera Iyer' }] }
  const assignments: StudentAssignment[] = [
    { id: 'a1', class_id: 'c1', title: 'Due today task', problem_text: 'Solve $x + 2 = 5$', due_on: day, created_at: '2026-12-15T00:00:00Z', state: 'todo', worksheet_id: null, done_at: null },
    { id: 'a2', class_id: 'c1', title: 'Overdue task', problem_text: 'Solve $2x = 8$', due_on: '2020-01-01', created_at: '2026-12-10T00:00:00Z', state: 'started', worksheet_id: 'w2', done_at: null },
    { id: 'a3', class_id: 'c1', title: 'Explain task', problem_text: 'Solve $x - 1 = 4$', due_on: '2099-01-01', created_at: '2026-12-14T00:00:00Z', state: 'explain', worksheet_id: 'w3', done_at: null },
    { id: 'a4', class_id: 'c1', title: 'Finished task', problem_text: 'Solve $x = 3$', due_on: day, created_at: '2026-12-12T00:00:00Z', state: 'done', worksheet_id: 'w4', done_at: new Date(Date.now() - 86_400_000).toISOString() },
  ]
  const opened = worksheet({
    id: 'w99',
    status: 'review',
    steps: [],
    class_name: '10-B Maths',
    problem_text: 'Solve $x + 2 = 5$',
    assignment: { id: 'a1', title: 'Due today task', due_on: day },
  })
  const { user, router, calls } = openApp('/', {
    'GET /me': () => enrolled,
    'GET /assignments': () => assignments,
    'GET /worksheets': () => ({ worksheets: [], has_more: false, checked: 0, solved: 0, topics: [], patterns: [] }),
    'GET /examples': () => [],
    'POST /assignments/a1/open': () => opened,
    'GET /worksheets/w99': () => opened,
  })
  expect(await screen.findByText('3 still open')).toBeInTheDocument()
  expect(screen.getByText('Set for you', { selector: 'dt' }).parentElement).toHaveTextContent('4')
  expect(screen.getByText('Due today', { selector: 'dt' }).parentElement).toHaveTextContent('1')
  expect(screen.getByText('Done in 7 days', { selector: 'dt' }).parentElement).toHaveTextContent('1')
  expect(screen.getByText('Overdue', { selector: 'dt' }).parentElement).toHaveTextContent('1')
  expect(screen.queryByText('Finished task')).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Solve it' }))
  await waitFor(() => expect(router.state.location.pathname).toBe('/p/w99'))
  expect(calls.some((call) => call.route === 'POST /assignments/a1/open')).toBe(true)
  expect(await screen.findByRole('heading', { name: 'Due today task' })).toBeInTheDocument()
  expect(screen.getByText('Work it out on paper first. Then type your steps, or add a photo.')).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: 'The problem' })).not.toBeInTheDocument()
})

it('shows class assignments on the student class page and lets the student leave', async () => {
  const enrolled = { ...student, classes: [{ id: 'c1', name: '10-B Maths', teacher: 'Meera Iyer' }] }
  const assignments: StudentAssignment[] = [
    { id: 'a1', class_id: 'c1', title: 'Class problem', problem_text: 'Find $x$', due_on: null, created_at: '2026-12-15T00:00:00Z', state: 'todo', worksheet_id: null, done_at: null },
    { id: 'a2', class_id: 'c2', title: 'Other class', problem_text: 'Find $y$', due_on: null, created_at: '2026-12-15T00:00:00Z', state: 'todo', worksheet_id: null, done_at: null },
  ]
  const { user, router, calls } = openApp('/class/c1', {
    'GET /me': () => enrolled,
    'GET /assignments': () => assignments,
    'DELETE /me/classes/c1': () => student,
    'GET /worksheets': () => ({ worksheets: [], has_more: false, checked: 0, solved: 0, topics: [], patterns: [] }),
    'GET /examples': () => [],
  })
  expect(await screen.findByRole('heading', { name: '10-B Maths' })).toBeInTheDocument()
  expect(screen.getByText('Taught by Meera Iyer')).toBeInTheDocument()
  expect(await screen.findByText('Class problem')).toBeInTheDocument()
  expect(screen.queryByText('Other class')).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Leave' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Leave 10-B Maths?' }))
  await user.click(dialog.getByRole('button', { name: 'Leave' }))
  await waitFor(() => expect(calls.some((call) => call.route === 'DELETE /me/classes/c1')).toBe(true))
  await waitFor(() => expect(router.state.location.pathname).toBe('/'))
})

it('keeps the answer closed on assigned problems across review, workspace, solved, and failed states', async () => {
  const assignment = { id: 'a1', title: 'Linear check', due_on: '2099-01-01' }
  const readPhoto = worksheet({
    status: 'review',
    assignment,
    steps: [{ text: '$2x - 6 = 5x + 9$', unsure: false, mark: null, evidence: [] }],
  })
  openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => readPhoto })
  expect(await screen.findByRole('heading', { name: 'Linear check' })).toBeInTheDocument()
  expect(screen.getByText(/Fix anything that was misread/)).toBeInTheDocument()
  expect(screen.queryByRole('textbox', { name: 'The problem' })).not.toBeInTheDocument()
  cleanup()

  openApp('/p/w2', {
    'GET /me': () => student,
    'GET /worksheets/w2': () => worksheet({ id: 'w2', assignment }),
  })
  expect(await screen.findByText('Your teacher set this problem, so its answer stays closed. Hints and the similar problem are open.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Show hint 1 of 4' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Show solution' })).not.toBeInTheDocument()
  expect(screen.queryByText(/of 3 tries/)).not.toBeInTheDocument()
  cleanup()

  openApp('/p/w3', {
    'GET /me': () => student,
    'GET /worksheets/w3': () => worksheet({ id: 'w3', status: 'solved', outcome: 'correct', error_step: null, assignment }),
  })
  expect(await screen.findByRole('link', { name: 'Back to the dashboard' })).toHaveAttribute('href', '/')
  expect(screen.queryByRole('heading', { name: 'Solution' })).not.toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Check another problem' })).not.toBeInTheDocument()
  cleanup()

  let sheet = worksheet({ id: 'w4', status: 'failed', error_code: 'unreadable_photo', failed_phase: 'reading', assignment })
  const reset = worksheet({ id: 'w4', status: 'review', steps: [], assignment })
  const { user } = openApp('/p/w4', {
    'GET /me': () => student,
    'GET /worksheets/w4': () => sheet,
    'POST /assignments/a1/open': () => (sheet = reset),
  })
  await user.click(await screen.findByRole('button', { name: 'Start again' }))
  expect(await screen.findByText('Work it out on paper first. Then type your steps, or add a photo.')).toBeInTheDocument()
})
