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

export interface Worksheet {
  id: string
  status: WorksheetStatus
  stage: 'translating' | 'verifying' | 'explaining' | null
  error_code: string | null
  failed_phase: 'reading' | 'checking' | null
  created_at: string
  parent_id: string | null
  class_name: string | null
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
}

export interface WorksheetSummary {
  id: string
  status: WorksheetStatus
  outcome: Outcome | null
  problem_text: string
  topic: Bilingual | null
  misconception: Bilingual | null
  is_practice: boolean
  created_at: string
}

export interface StudentHome {
  worksheets: WorksheetSummary[]
  has_more: boolean
  checked: number
  solved: number
  patterns: { misconception: Misconception; count: number; solved: number }[]
}

export type TimeRange = '7' | '30' | '90' | 'all'
export type SubjectFilter = 'all' | 'math' | 'physics'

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
