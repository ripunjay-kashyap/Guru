import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { useNavigate } from 'react-router'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import { MathText } from './MathText'
import { ErrorNote, LoadFailure, Loading, Skeleton, Spinner } from './ui'

/** Saved problems that open at once, because nothing in them waits for the tutor. */
export function Examples() {
  const { t, pick } = useLanguage()
  const navigate = useNavigate()
  const client = useQueryClient()
  const { data, error, refetch } = useQuery({ queryKey: ['examples'], queryFn: api.examples, staleTime: Infinity })
  const open = useMutation({
    mutationFn: api.openExample,
    onSuccess: (worksheet) => {
      client.setQueryData(['worksheet', worksheet.id], worksheet)
      void navigate(`/p/${worksheet.id}`)
    },
  })
  return (
    <section aria-labelledby="examples">
      <h2 id="examples" className="text-xl">
        {t.readyExamples}
      </h2>
      <p className="mt-1 text-ink-2">{t.readyExamplesBody}</p>
      {error && <LoadFailure error={error} retry={() => void refetch()} />}
      {!data && !error && (
        <Loading>
          <Skeleton className="mt-4 h-40" />
        </Loading>
      )}
      {data && (
        <ul className="mt-4 divide-y divide-rule overflow-hidden rounded-xl bg-sheet shadow-lift">
          {data.map((problem) => (
            <li key={problem.id}>
              <button
                type="button"
                onClick={() => open.mutate(problem.id)}
                disabled={open.isPending}
                className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-sunk focus-visible:-outline-offset-2"
              >
                <span className="min-w-0">
                  <span className="block font-semibold">{pick(problem.title)}</span>
                  <span className="mt-0.5 line-clamp-2 text-[0.9375rem] text-ink-2">
                    <MathText>{problem.problem_text}</MathText>
                  </span>
                </span>
                {open.isPending && open.variables === problem.id ? <Spinner className="size-5 shrink-0 text-pen" /> : <ChevronRight aria-hidden className="size-5 shrink-0 text-ink-3" />}
              </button>
            </li>
          ))}
        </ul>
      )}
      <ErrorNote error={open.error} className="mt-3" />
    </section>
  )
}
