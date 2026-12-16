export type Language = 'en' | 'hi'
export type Role = 'student' | 'teacher'
/** Keyed by language. Conversation turns only have the language they were written in. */
export type Bilingual = Partial<Record<Language, string>>

export interface Me {
  id: string
  name: string
  email: string
  role: Role
  language: Language
  /** Trying the app without an account. */
  guest: boolean
  classes: { id: string; name: string; teacher: string }[]
}

export interface Misconception {
  slug: string
  name: Bilingual
  description: Bilingual
}

export type WorksheetStatus = 'reading' | 'review' | 'checking' | 'tutoring' | 'solved' | 'revealed' | 'failed'
export type Outcome = 'error' | 'correct' | 'unfinished'
export type Mark = 'right' | 'wrong' | 'carried' | 'after_error' | 'unchecked'

export interface Evidence {
  verdict: 'pass' | 'fail' | 'unknown'
  code: string
  method: 'symbolic' | 'numeric' | null
  read_as: string | null
  details: {
    point?: Record<string, string>
    left?: string
    right?: string
    true?: string[]
    row?: number
    column?: number
  }
}

export interface Step {
  text: string
  unsure: boolean
  mark: Mark | null
  evidence: Evidence[]
}

export type AttemptVerdict = 'solved' | 'step_ok' | 'wrong' | 'unclear' | 'not_counted'

export interface Turn {
  id: string
  kind: 'hint' | 'attempt' | 'feedback' | 'question' | 'reply'
  text: Bilingual
  meta: { level?: number; verdict?: AttemptVerdict; verified?: boolean; counted?: boolean }
  created_at: string
}

/** One weight on the scale. `lifts` is a term that is taken away, and `label` is LaTeX. */
export interface ScaleTerm {
  label: string
  lifts: boolean
  unknown: boolean
}
/** `tilt` runs from -1 (left side down) to 1 (right side down). */
export interface Balance {
  left: ScaleTerm[]
  right: ScaleTerm[]
  tilt: number
}
export interface Reach {
  reach: number
}
export interface ScalePicture {
  kind: 'scale'
  start: Balance
}
export interface RoadPicture {
  kind: 'road'
  goal: number
}

/** `shown` is LaTeX with a `\square` where the choice goes. What a choice leads to is sent once it has been made. */
export interface BoardGap {
  shown: string
  choices: { value: string; says: Bilingual | null; right: boolean | null; after: Balance | Reach | null }[]
  picked: number[]
}

export interface RedPenBoard {
  kind: 'redpen'
  status: 'ready'
  at: 'find' | 'explain' | 'done' | 'shown'
  passed: boolean
  lines: string[]
  /** Lines the student suspected that are still true. */
  ticked: number[]
  found: number | null
  tries: { text: string; reply: string; understood: boolean }[]
  tries_left: number
  original: string | null
  why: Bilingual | null
  another: boolean
}

export interface TwinBoard {
  kind: 'twin'
  status: 'ready'
  at: 'gap' | 'question' | 'second' | 'own'
  passed: boolean
  helps: number
  /** More help is still being written. */
  writing: boolean
  problem_text: Bilingual
  lines: string[]
  gap: BoardGap
  picture: ScalePicture | RoadPicture | null
  question: { ask: Bilingual; options: Bilingual[]; picked: number[]; best: number | null } | null
  step: { line: string; why: Bilingual } | null
  rule: Bilingual | null
  second: { problem_text: Bilingual; lines: string[]; gap: BoardGap } | null
}

export type Board = RedPenBoard | TwinBoard | { kind: 'redpen' | 'twin'; status: 'preparing' }

export interface Worksheet {
  id: string
  status: WorksheetStatus
  stage: 'translating' | 'verifying' | 'explaining' | null
  error_code: string | null
  failed_phase: 'reading' | 'checking' | null
  created_at: string
  parent_id: string | null
  class_name: string | null
  /** Set by a teacher, so the answer stays closed for good. */
  assignment: { id: string; title: string; due_on: string | null } | null
  example: boolean
  subject: 'math' | 'physics' | null
  topic: Bilingual | null
  problem_text: string
  problem_image: string | null
  work_image: string | null
  steps: Step[]
  outcome: Outcome | null
  verified: boolean
  error_step: number | null
  headline: Bilingual | null
  why: Bilingual | null
  misconception: Misconception | null
  hints_used: number
  hints_total: number
  attempts: number
  attempts_needed: number
  can_reveal: boolean
  answers: { symbol: string; name: string; latex: string[]; unit: string }[]
  answer_region: string | null
  solution: { steps: Bilingual[]; takeaway: Bilingual } | null
  turns: Turn[]
  board: Board | null
}

export interface WorksheetSummary {
  id: string
  status: WorksheetStatus
  outcome: Outcome | null
  problem_text: string
  topic: Bilingual | null
  misconception: Bilingual | null
  is_practice: boolean
  example: boolean
  created_at: string
}

export interface ReadyProblem {
  id: string
  title: Bilingual
  problem_text: string
  outcome: 'error' | 'correct'
}

export interface StudentHome {
  worksheets: WorksheetSummary[]
  has_more: boolean
  checked: number
  solved: number
  topics: { topic: Bilingual; checked: number; solved: number }[]
  patterns: { misconception: Misconception; count: number; solved: number }[]
}

export type TimeRange = '7' | '30' | '90' | 'all'
export type SubjectFilter = 'all' | 'math' | 'physics'

export type AssignmentState = 'todo' | 'started' | 'explain' | 'done'

export interface StudentAssignment {
  id: string
  class_id: string
  title: string
  problem_text: string
  /** A calendar day, without a time. */
  due_on: string | null
  created_at: string
  state: AssignmentState
  worksheet_id: string | null
  done_at: string | null
}

export interface AssignmentResult {
  student_id: string
  name: string
  state: AssignmentState
  outcome: Outcome | null
  tries: number
  hints: number
  understood: boolean
  misconception: Bilingual | null
}

export interface TeacherAssignment {
  id: string
  title: string
  problem_text: string
  due_on: string | null
  created_at: string
  results: AssignmentResult[]
}

export interface NewAssignment {
  title: string
  problem_text: string
  due_on: string | null
}

export interface TeacherOverview {
  students: number
  done_this_week: number
  need_practice: number
  chapters: { topic: Bilingual; subject: 'math' | 'physics'; checked: number; right: number; students: number }[]
  questions: { id: string; student: string; class_id: string; class_name: string; assignment: string; text: string; created_at: string }[]
}

export interface TeacherClass {
  id: string
  name: string
  join_code: string
  students: number
  mistakes_this_week: number
  top_misconception: Bilingual | null
}

export interface Cluster {
  misconception: Misconception
  count: number
  previous: number | null
  students: number
  solved: number
  verified: number
  topics: { topic: Bilingual; count: number }[]
}

export interface RosterRow {
  id: string
  name: string
  joined_at: string
  checked: number
  mistakes: number
  solved: number
  right: number
  understood: number
  top_misconception: Bilingual | null
  last_active: string | null
}

export interface ClassDashboard {
  id: string
  name: string
  join_code: string
  checked: number
  mistakes: number
  active_students: number
  solved_after_mistake: number
  /** Problems whose first version was already right. */
  right: number
  /** Of those, how often the student could also say what was wrong with the broken line. */
  understood: number
  clusters: Cluster[]
  timeline: { day: string; count: number }[]
  roster: RosterRow[]
}

export interface ReteachPlan {
  insight: string
  likely_cause: string
  activity: string[]
  quick_checks: { question: string; answer: string }[]
  mistake_count: number
  created_at: string
}

export interface ClusterDetail {
  misconception: Misconception
  count: number
  examples: {
    id: string
    student: string
    problem_text: string
    steps: string[]
    error_step: number
    summary: Bilingual
    topic: Bilingual | null
    verified: boolean
    solved: boolean
    created_at: string
  }[]
  reteach: ReteachPlan | null
}
