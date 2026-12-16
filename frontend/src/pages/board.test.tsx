import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { BoardGap, RedPenBoard, TwinBoard, Worksheet } from '../lib/types'
import { fail, openApp, student, worksheet } from '../test-utils'

const level = { left: [{ label: '3 x', lifts: false, unknown: true }, { label: '7', lifts: true, unknown: false }], right: [{ label: '5', lifts: false, unknown: false }], tilt: 0 }
const tipped = { ...level, tilt: -1 }

const gap = (picked: number[] = [], known: number[] = picked): BoardGap => ({
  shown: String.raw`3x = 5 \;\square\; 7`,
  picked,
  choices: ['-', '+', String.raw`\times`].map((value, i) => ({
    value,
    says: known.includes(i) ? { en: i === 1 ? 'Both sides gained 7.' : 'The right side lost 7.', hi: 'तराज़ू' } : null,
    right: known.includes(i) ? i === 1 : null,
    after: known.includes(i) ? (i === 1 ? level : tipped) : null,
  })),
})

const twin = (changes: Partial<TwinBoard> = {}): TwinBoard => ({
  kind: 'twin',
  status: 'ready',
  at: 'gap',
  passed: false,
  helps: 0,
  writing: false,
  problem_text: { en: 'Solve the twin', hi: 'जुड़वाँ प्रश्न' },
  lines: ['$3x - 7 = 5$'],
  gap: gap(),
  picture: { kind: 'scale', start: level },
  question: null,
  step: null,
  rule: null,
  second: null,
  ...changes,
})
const question = { ask: { en: 'What can we do to both sides?', hi: 'क्या करें?' }, options: [{ en: 'Add 7' }, { en: 'Take 7 away' }, { en: 'Multiply' }], picked: [], best: null }

const redPen = (changes: Partial<RedPenBoard> = {}): RedPenBoard => ({
  kind: 'redpen',
  status: 'ready',
  at: 'find',
  passed: false,
  lines: ['$2x - 3 = 5x + 9$', '$2x - 5x = 9 + 6$', '$x = -5$'],
  ticked: [],
  found: null,
  tries: [],
  tries_left: 3,
  original: null,
  why: null,
  another: false,
  ...changes,
})
const solved = (board: Worksheet['board']) =>
  worksheet({
    status: 'solved',
    outcome: 'correct',
    error_step: null,
    headline: { en: 'All correct' },
    steps: ['$2x - 6 = 5x + 9$', '$2x - 5x = 9 + 6$', '$x = -5$'].map((text) => ({ text, unsure: false, mark: 'right', evidence: [] })),
    answers: [{ symbol: 'x', name: 'x', latex: ['-5'], unit: '' }],
    board,
  })

it('tips the scale on a wrong choice, then asks a smaller question', async () => {
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet({ board: twin() }),
    'POST /worksheets/w1/board/choice': () => worksheet({ hints_used: 1, board: twin({ at: 'question', helps: 1, gap: gap([0]), question }) }),
  })
  const board = within(await screen.findByRole('region', { name: 'A similar problem' }))
  expect(board.getByRole('img', { name: 'The scale is level' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Show hint/ })).not.toBeInTheDocument()
  expect(screen.getByText(/once you have used all the help on the similar problem/)).toBeInTheDocument()
  await user.click(board.getByRole('button', { name: '-' }))
  expect(await board.findByText('The right side lost 7.')).toBeInTheDocument()
  expect(board.getByRole('img', { name: 'The scale tips to the left' })).toBeInTheDocument()
  expect(board.getByRole('button', { name: 'Take 7 away' })).toBeEnabled()
  expect(calls.at(-1)?.body).toEqual({ part: 'gap', choice: 0 })
})

it('sends "I am not sure" as no choice', async () => {
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet({ board: twin() }),
    'POST /worksheets/w1/board/choice': () => worksheet({ board: twin({ at: 'question', helps: 1, question }) }),
  })
  await user.click(await screen.findByRole('button', { name: 'I am not sure' }))
  expect(await screen.findByText('What can we do to both sides?')).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({ part: 'gap', choice: null })
})

it('goes back to their own line once the idea is there, with more help on offer', async () => {
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet({ board: twin({ at: 'own', passed: true, gap: gap([1]), rule: { en: 'That is why it flips.' } }) }),
    'POST /worksheets/w1/board/help': () => worksheet({ hints_used: 1, board: twin({ at: 'own', helps: 1, gap: gap([1]), question: { ...question, best: 0 } }) }),
  })
  expect(await screen.findByText('Now fix your own line 2.')).toBeInTheDocument()
  expect(screen.getByText('That is why it flips.')).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Your next step or answer' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Help me more with this idea' }))
  await waitFor(() => expect(calls.at(-1)?.route).toBe('POST /worksheets/w1/board/help'))
  expect(await screen.findByText('1 of 4 helps')).toBeInTheDocument()
})

it('shows how far the cyclist went', async () => {
  const road = (picked: number[]): BoardGap => ({
    shown: String.raw`18 = \square`,
    picked,
    choices: [
      { value: '18', says: picked.length ? { en: 'Copied.' } : null, right: picked.length ? false : null, after: picked.length ? { reach: 180 } : null },
      { value: '5', says: null, right: null, after: null },
      { value: '64.8', says: null, right: null, after: null },
    ],
  })
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet({ board: twin({ picture: { kind: 'road', goal: 50 }, gap: road([]) }) }),
    'POST /worksheets/w1/board/choice': () => worksheet({ board: twin({ picture: { kind: 'road', goal: 50 }, gap: road([0]) }) }),
  })
  expect(await screen.findByRole('img', { name: /flag marks where/ })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: '18' }))
  expect(await screen.findByRole('img', { name: 'Went past the flag, to 180 m' })).toBeInTheDocument()
})

it('shows the marks before the explanation is written, and keeps asking until it is', async () => {
  const states = [worksheet({ stage: 'explaining', headline: null, why: null, board: { kind: 'twin', status: 'preparing' } }), worksheet({ board: twin() })]
  openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => (states.length > 1 ? states.shift() : states[0]) })
  expect(await screen.findByText('Writing a similar problem for you')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Line 2: First mistake/ })).toBeInTheDocument()
  expect(await screen.findByText('A term kept its old sign', undefined, { timeout: 3000 })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'A similar problem' })).toBeInTheDocument()
})

it('offers to write the explanation again when it failed', async () => {
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => worksheet({ headline: null, why: null, error_code: 'ai_busy' }),
    'POST /worksheets/w1/retry': () => worksheet(),
  })
  expect(await screen.findByRole('alert')).toHaveTextContent('The tutor is very busy right now.')
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('A term kept its old sign')).toBeInTheDocument()
})

it('puts their own working away while the broken line is hidden', async () => {
  const { user, calls } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => solved(redPen()),
    'POST /worksheets/w1/board/line': (body) => solved((body as { line: number }).line === 1 ? redPen({ at: 'explain', ticked: [3], found: 1 }) : redPen({ ticked: [3] })),
    'POST /worksheets/w1/board/reason': () =>
      solved(redPen({ at: 'done', passed: true, ticked: [3], found: 1, tries: [{ text: 'The 2 missed the 3', reply: 'Exactly.', understood: true }], original: '$2x - 6 = 5x + 9$', why: { en: 'Both terms are multiplied.' } })),
  })
  await user.click(await screen.findByRole('button', { name: 'Give me the red pen' }))
  expect(screen.queryByRole('list', { name: 'Your working' })).not.toBeInTheDocument()
  expect(screen.queryByText('Solution')).not.toBeInTheDocument()
  const sheet = within(screen.getByRole('list', { name: 'Your solution with one line broken' }))
  await user.click(sheet.getByRole('button', { name: /Line 3/ }))
  expect(await screen.findByText('Line 3 is still true. Keep looking.')).toBeInTheDocument()
  expect(sheet.queryByRole('button', { name: /Line 3/ })).not.toBeInTheDocument()
  await user.click(sheet.getByRole('button', { name: /Line 1/ }))
  const box = await screen.findByRole('textbox', { name: 'What is wrong with this line' })
  await user.type(box, 'The 2 missed the 3{Enter}')
  expect(await screen.findByText('It’s yours')).toBeInTheDocument()
  expect(screen.getByText('Both terms are multiplied.')).toBeInTheDocument()
  expect(screen.getByText('Solution')).toBeInTheDocument()
  expect(calls.at(-1)?.body).toEqual({ text: 'The 2 missed the 3', language: 'en' })
})

it('keeps a reason that could not be sent', async () => {
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => solved(redPen({ at: 'explain', found: 1 })),
    'POST /worksheets/w1/board/reason': () => fail(503, 'ai_busy'),
  })
  const box = await screen.findByRole('textbox', { name: 'What is wrong with this line' })
  await user.type(box, 'the sign{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('very busy')
  expect(box).toHaveValue('the sign')
})

it('lets a student leave the red pen for later', async () => {
  const { user } = openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => solved(redPen({ ticked: [2] })) })
  await user.click(await screen.findByRole('button', { name: 'Not now' }))
  expect(screen.getByRole('list', { name: 'Your working' })).toBeInTheDocument()
  expect(screen.getByText('Solution')).toBeInTheDocument()
})

it('offers another line after the explanation was given away', async () => {
  const { user } = openApp('/p/w1', {
    'GET /me': () => student,
    'GET /worksheets/w1': () => solved(redPen({ at: 'shown', found: 1, tries_left: 0, another: true, original: '$2x - 6 = 5x + 9$', why: { en: 'Both terms.' } })),
    'POST /worksheets/w1/board/another': () => solved(redPen({ lines: ['$2x - 6 = 5x + 9$', '$2x - 5x = 9 - 6$', '$x = -5$'] })),
  })
  await user.click(await screen.findByRole('button', { name: 'Try another line' }))
  expect(await screen.findByText('One line is now wrong. Which one?')).toBeInTheDocument()
})

it('starts a question with the line it is about', async () => {
  const { user, calls } = openApp('/p/w1', { 'GET /me': () => student, 'GET /worksheets/w1': () => worksheet(), 'POST /worksheets/w1/questions': () => worksheet() })
  await user.click(await screen.findByRole('radio', { name: 'Ask a question' }))
  await user.click(screen.getByRole('button', { name: 'Line 1' }))
  await user.click(screen.getByRole('button', { name: 'Line 2' }))
  await user.type(screen.getByRole('textbox', { name: 'Your question' }), 'why minus?{Enter}')
  await waitFor(() => expect(calls.at(-1)?.body).toEqual({ text: 'Line 2: why minus?', language: 'en' }))
})
