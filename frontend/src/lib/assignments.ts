import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api } from './api'
import type { StudentAssignment } from './types'

const WEEK = 7 * 86_400_000

/** The calendar day here, written like the due dates that the server sends. */
export function today(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`
}

export function count(assignments: StudentAssignment[], now = new Date()) {
  const open = assignments.filter((item) => item.state !== 'done')
  const day = today(now)
  return {
    all: assignments.length,
    open: open.length,
    dueToday: open.filter((item) => item.due_on === day).length,
    overdue: open.filter((item) => item.due_on !== null && item.due_on < day).length,
    doneThisWeek: assignments.filter((item) => item.done_at !== null && now.getTime() - new Date(item.done_at).getTime() < WEEK).length,
  }
}

/** What to do next comes first: by due date, and then everything that has none. */
export const byDueDate = (a: StudentAssignment, b: StudentAssignment) =>
  (a.due_on ?? '9999').localeCompare(b.due_on ?? '9999') || a.created_at.localeCompare(b.created_at)

export const useAssignments = (enabled: boolean) =>
  useQuery({ queryKey: ['assignments'], queryFn: api.assignments, enabled, staleTime: 0 })

/** Starts the problem, or picks it up where the student left it. */
export function useOpenAssignment() {
  const client = useQueryClient()
  const navigate = useNavigate()
  return useMutation({
    mutationFn: api.openAssignment,
    onSuccess: (worksheet) => {
      client.setQueryData(['worksheet', worksheet.id], worksheet)
      void navigate(`/p/${worksheet.id}`)
    },
  })
}
