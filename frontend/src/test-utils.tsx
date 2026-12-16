import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { LanguageProvider } from './lib/language'
import type { Me, Worksheet } from './lib/types'
import { routes } from './routes'

type Reply = unknown
type Handler = (body: Record<string, unknown> | FormData | null) => Reply

/** Marks a reply as a failure with a status and an error code. */
export const fail = (status: number, code: string) => ({ __status: status, code })

/** Runs the whole app against a scripted server. A request that no test expected fails the test. */
export function openApp(path: string, server: Record<string, Handler>) {
  const calls: { route: string; body: unknown }[] = []
  vi.stubGlobal('fetch', (url: string, init: RequestInit = {}) => {
    const route = `${init.method ?? 'GET'} ${url.replace('/api', '')}`
    const handler = server[route] ?? server[route.split('?')[0] ?? '']
    if (!handler) throw new Error(`unexpected request: ${route}`)
    const body = typeof init.body === 'string' ? (JSON.parse(init.body) as Record<string, unknown>) : ((init.body as FormData | undefined) ?? null)
    calls.push({ route, body })
    const reply = handler(body)
    const status = (reply as { __status?: number } | null)?.__status ?? (reply === undefined ? 204 : 200)
    return Promise.resolve(new Response(status === 204 ? null : JSON.stringify(reply), { status }))
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={client}>
      <LanguageProvider>
        <RouterProvider router={router} />
      </LanguageProvider>
    </QueryClientProvider>,
  )
  return { user: userEvent.setup(), calls, router }
}

export const student: Me = { id: 's1', name: 'Asha Rao', email: 'asha@example.com', role: 'student', language: 'en', guest: false, classes: [] }
export const teacher: Me = { ...student, id: 't1', name: 'Meera Iyer', role: 'teacher' }

export function worksheet(changes: Partial<Worksheet> = {}): Worksheet {
  return {
    id: 'w1',
    status: 'tutoring',
    stage: null,
    error_code: null,
    failed_phase: null,
    created_at: '2026-12-16T05:00:00Z',
    parent_id: null,
    class_name: null,
    assignment: null,
    example: false,
    subject: 'math',
    topic: { en: 'Linear equations', hi: 'रैखिक समीकरण' },
    problem_text: 'Solve $2(x-3) = 5x + 9$',
    problem_image: null,
    work_image: null,
    steps: [
      { text: '$2x - 6 = 5x + 9$', unsure: false, mark: 'right', evidence: [{ verdict: 'pass', code: 'equal', method: 'symbolic', read_as: '2 x - 6 = 5 x + 9', details: {} }] },
      { text: '$2x - 5x = 9 - 6$', unsure: false, mark: 'wrong', evidence: [{ verdict: 'fail', code: 'breaks_solution', method: 'numeric', read_as: '2 x - 5 x = 9 - 6', details: {} }] },
      { text: '$x = -1$', unsure: false, mark: 'carried', evidence: [] },
    ],
    outcome: 'error',
    verified: true,
    error_step: 2,
    headline: { en: 'A term kept its old sign', hi: 'पद का चिह्न नहीं बदला' },
    why: { en: 'Crossing the equals sign flips the sign.', hi: 'बराबर के पार जाने पर चिह्न बदलता है।' },
    misconception: null,
    hints_used: 0,
    hints_total: 4,
    attempts: 0,
    attempts_needed: 3,
    can_reveal: false,
    answers: [],
    answer_region: null,
    solution: null,
    turns: [],
    board: null,
    ...changes,
  }
}
