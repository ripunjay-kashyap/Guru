import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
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
        <ul className="mt-4 grid gap-4 @xl/main:grid-cols-2 @4xl/main:grid-cols-4">
          {data.map((problem, i) => {
            const featured = i === 0
            return (
              <li key={problem.id} className={featured ? '@xl/main:col-span-2 @4xl/main:row-span-2' : ''}>
                <button
                  type="button"
                  onClick={() => open.mutate(problem.id)}
                  disabled={open.isPending}
                  className={`pressable flex h-full w-full flex-col items-start rounded-[1.625rem] border p-5 text-left shadow-lift ${featured ? 'border-pen bg-pen text-on-pen hover:bg-pen-strong @4xl/main:p-7' : 'border-line bg-sheet hover:border-ink-3'}`}
                >
                  <span className={`rounded-full px-2.5 py-0.5 text-sm font-semibold ${problem.outcome === 'correct' ? 'bg-red-wash text-red' : 'bg-blue-wash text-blue'}`}>
                    {problem.outcome === 'correct' ? t.redPen : t.twinProblem}
                  </span>
                  <span className={`mt-3 block font-semibold tracking-tight ${featured ? 'text-2xl @4xl/main:text-3xl' : 'text-[1.0625rem]'}`}>{pick(problem.title)}</span>
                  <span className={`mt-1 line-clamp-3 ${featured ? 'opacity-80' : 'text-[0.9375rem] text-ink-2'}`}>
                    <MathText>{problem.problem_text}</MathText>
                  </span>
                  <span className="mt-auto flex w-full items-center justify-end pt-4">
                    {open.isPending && open.variables === problem.id ? <Spinner className="size-5" /> : <ArrowRight aria-hidden className="size-5" />}
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
      <ErrorNote error={open.error} className="mt-3" />
    </section>
  )
}
