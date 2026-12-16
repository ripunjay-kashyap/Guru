import type {
  ClassDashboard,
  ClusterDetail,
  Language,
  Me,
  ReadyProblem,
  NewAssignment,
  ReteachPlan,
  Role,
  StudentAssignment,
  StudentHome,
  SubjectFilter,
  TeacherAssignment,
  TeacherClass,
  TeacherOverview,
  TimeRange,
  Worksheet,
} from './types'

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(code)
  }
}

const unreachable = () => new ApiError(0, 'offline')

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      credentials: 'same-origin',
      ...(body !== undefined && {
        headers: isForm ? undefined : { 'Content-Type': 'application/json' },
        body: isForm ? body : JSON.stringify(body),
      }),
    })
  } catch {
    throw unreachable()
  }
  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => null)
  if (response.ok) return data as T
  const error = data as { code?: string; details?: Record<string, unknown> } | null
  // A proxy in front of a stopped server answers with an error page that has no code.
  if (!error?.code) throw response.status >= 500 ? unreachable() : new ApiError(response.status, 'internal')
  throw new ApiError(response.status, error.code, error.details)
}

export interface NewProblem {
  problemText: string
  workingText: string
  problemImage: Blob | null
  workImage: Blob | null
  classId: string
}

const range = (days: TimeRange, subject: SubjectFilter) => new URLSearchParams({ days, subject }).toString()

export const api = {
  me: () => request<Me | null>('GET', '/me'),
  signUp: (body: { name: string; email: string; password: string; role: Role; language: Language; join_code?: string }) =>
    request<Me>('POST', '/auth/signup', body),
  signIn: (body: { email: string; password: string }) => request<Me>('POST', '/auth/signin', body),
  tryAsGuest: (language: Language) => request<Me>('POST', '/auth/guest', { language }),
  switchSides: () => request<Me>('POST', '/auth/guest/switch'),
  signOut: () => request<undefined>('POST', '/auth/signout'),
  setLanguage: (language: Language) => request<Me>('PATCH', '/me', { language }),
  joinClass: (join_code: string) => request<Me>('POST', '/me/classes', { join_code }),
  leaveClass: (id: string) => request<Me>('DELETE', `/me/classes/${id}`),

  home: (offset = 0) => request<StudentHome>('GET', `/worksheets?offset=${offset}`),
  examples: () => request<ReadyProblem[]>('GET', '/examples'),
  openExample: (id: string) => request<Worksheet>('POST', `/examples/${id}`),
  worksheet: (id: string) => request<Worksheet>('GET', `/worksheets/${id}`),
  create: (problem: NewProblem) => {
    const form = new FormData()
    form.set('problem_text', problem.problemText)
    form.set('working_text', problem.workingText)
    form.set('class_id', problem.classId)
    if (problem.problemImage) form.set('problem_image', problem.problemImage, 'problem.jpg')
    if (problem.workImage) form.set('work_image', problem.workImage, 'working.jpg')
    return request<Worksheet>('POST', '/worksheets', form)
  },
  addWorkingPhoto: (id: string, photo: Blob) => {
    const form = new FormData()
    form.set('work_image', photo, 'working.jpg')
    return request<Worksheet>('PUT', `/worksheets/${id}/photo`, form)
  },
  check: (id: string, problem_text: string, steps: string[]) =>
    request<Worksheet>('POST', `/worksheets/${id}/check`, { problem_text, steps }),
  retry: (id: string) => request<Worksheet>('POST', `/worksheets/${id}/retry`),
  hint: (id: string, level: number) => request<Worksheet>('POST', `/worksheets/${id}/hints`, { level }),
  attempt: (id: string, text: string, language: Language) =>
    request<Worksheet>('POST', `/worksheets/${id}/attempts`, { text, language }),
  ask: (id: string, text: string, language: Language) =>
    request<Worksheet>('POST', `/worksheets/${id}/questions`, { text, language }),
  pickLine: (id: string, line: number) => request<Worksheet>('POST', `/worksheets/${id}/board/line`, { line }),
  giveReason: (id: string, text: string, language: Language) =>
    request<Worksheet>('POST', `/worksheets/${id}/board/reason`, { text, language }),
  anotherLine: (id: string) => request<Worksheet>('POST', `/worksheets/${id}/board/another`),
  /** `choice` is null for "I am not sure", which opens the next bit of help. */
  choose: (id: string, part: 'gap' | 'question' | 'second', choice: number | null) =>
    request<Worksheet>('POST', `/worksheets/${id}/board/choice`, { part, choice }),
  moreHelp: (id: string) => request<Worksheet>('POST', `/worksheets/${id}/board/help`),
  reveal: (id: string) => request<Worksheet>('POST', `/worksheets/${id}/reveal`),
  practise: (id: string, language: Language) => request<Worksheet>('POST', `/worksheets/${id}/practice`, { language }),

  assignments: () => request<StudentAssignment[]>('GET', '/assignments'),
  openAssignment: (id: string) => request<Worksheet>('POST', `/assignments/${id}/open`),

  transcribe: (audio: Blob, language: Language) => {
    const form = new FormData()
    form.set('audio', audio, 'speech.wav')
    form.set('language', language)
    return request<{ text: string }>('POST', '/transcribe', form)
  },

  overview: () => request<TeacherOverview>('GET', '/overview'),
  classAssignments: (classId: string) => request<TeacherAssignment[]>('GET', `/classes/${classId}/assignments`),
  setAssignment: (classId: string, body: NewAssignment) => request<TeacherAssignment>('POST', `/classes/${classId}/assignments`, body),
  withdrawAssignment: (classId: string, id: string) => request<undefined>('DELETE', `/classes/${classId}/assignments/${id}`),
  classes: () => request<TeacherClass[]>('GET', '/classes'),
  createClass: (name: string) => request<TeacherClass>('POST', '/classes', { name }),
  renameClass: (id: string, name: string) => request<TeacherClass>('PATCH', `/classes/${id}`, { name }),
  changeCode: (id: string) => request<TeacherClass>('POST', `/classes/${id}/code`),
  removeStudent: (classId: string, studentId: string) =>
    request<undefined>('DELETE', `/classes/${classId}/students/${studentId}`),
  dashboard: (id: string, days: TimeRange, subject: SubjectFilter) =>
    request<ClassDashboard>('GET', `/classes/${id}/dashboard?${range(days, subject)}`),
  cluster: (id: string, slug: string, days: TimeRange, subject: SubjectFilter, language: Language) =>
    request<ClusterDetail>('GET', `/classes/${id}/clusters/${slug}?${range(days, subject)}&language=${language}`),
  reteach: (id: string, slug: string, language: Language) =>
    request<ReteachPlan>('POST', `/classes/${id}/clusters/${slug}/reteach`, { language }),
  exportUrl: (id: string, days: TimeRange, subject: SubjectFilter) => `/api/classes/${id}/export.csv?${range(days, subject)}`,
}
