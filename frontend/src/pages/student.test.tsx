import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Turn } from '../lib/types'
import { fail, openApp, student, worksheet } from '../test-utils'

const turn = (changes: Partial<Turn>): Turn => ({ id: crypto.randomUUID(), kind: 'hint', text: { en: 'x' }, meta: {}, created_at: '2026-12-16T05:00:00Z', ...changes })

it('signs up a student with the code from an invite link', async () => {
  const { user, calls } = openApp('/join/ABC234', {
    'GET /me': () => null,
    'POST /auth/signup': () => student,
    'GET /worksheets': () => ({ worksheets: [], has_more: false, checked: 0, solved: 0, patterns: [] }),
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
  expect(await screen.findByText('Turning each line into algebra')).toBeInTheDocument()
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
