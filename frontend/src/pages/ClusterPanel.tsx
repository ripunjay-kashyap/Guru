import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BadgeCheck, CircleCheck } from 'lucide-react'
import { MathText } from '../components/MathText'
import { Sheet, type SheetLine } from '../components/Sheet'
import { Button, Dialog, ErrorNote, LoadFailure, Loading, Skeleton } from '../components/ui'
import { api } from '../lib/api'
import { useLanguage } from '../lib/language'
import type { Cluster, ClusterDetail, ReteachPlan, SubjectFilter, TimeRange } from '../lib/types'

interface Props {
  classId: string
  slug: string | null
  cluster: Cluster | undefined
  days: TimeRange
  subject: SubjectFilter
  onClose: () => void
}

export function ClusterPanel({ classId, slug, cluster, days, subject, onClose }: Props) {
  const { t, pick, language } = useLanguage()
  const client = useQueryClient()
  const key = ['cluster', classId, slug, days, subject, language]
  const { data, error, refetch } = useQuery({
    queryKey: key,
    queryFn: () => api.cluster(classId, slug ?? '', days, subject, language),
    enabled: slug !== null,
    staleTime: 0,
  })
  const plan = useMutation({
    mutationFn: (target: string) => api.reteach(classId, target, language),
    onSuccess: (reteach) => client.setQueryData<ClusterDetail>(key, (now) => (now ? { ...now, reteach } : now)),
  })
  const misconception = data?.misconception ?? cluster?.misconception
  return (
    <Dialog open={slug !== null} onClose={onClose} title={pick(misconception?.name) || t.misconceptions} side>
      <p className="text-lg text-ink-2">{pick(misconception?.description)}</p>
      {error && !data && <LoadFailure error={error} retry={() => void refetch()} />}
      {!data && !error && (
        <Loading>
          <Skeleton className="mt-6 h-28" />
          <Skeleton className="mt-6 h-56" />
        </Loading>
      )}
      {data && (
        <>
          {data.count > 0 && slug && (
            <section className="mt-6 rounded-xl bg-sunk p-5">
              {data.reteach && <Plan plan={data.reteach} />}
              <div className={data.reteach ? 'mt-5 border-t border-line pt-4' : ''}>
                {data.reteach && days === 'all' && subject === 'all' && data.count > data.reteach.mistake_count && (
                  <p className="mb-2 text-ink-2">{t.planStale(data.count - data.reteach.mistake_count)}</p>
                )}
                <Button variant={data.reteach ? 'secondary' : 'primary'} small={data.reteach !== null} busy={plan.isPending} onClick={() => plan.mutate(slug)}>
                  {plan.isPending ? t.planning : data.reteach ? t.planAgain : t.planReteach}
                </Button>
                {!data.reteach && <p className="mt-2 text-[0.9375rem] text-ink-2">{t.planIntro}</p>}
                <ErrorNote error={plan.error} className="mt-3" />
              </div>
            </section>
          )}
          <section aria-labelledby="examples" className="mt-8">
            <div className="flex items-baseline justify-between gap-4">
              <h3 id="examples" className="text-xl">
                {t.examples}
              </h3>
              {data.examples.length < data.count && <p className="text-[0.9375rem] text-ink-3">{t.examplesShown(data.examples.length, data.count)}</p>}
            </div>
            {data.count === 0 && <p className="mt-2 text-ink-2">{t.noMistakesBody}</p>}
            <ul className="mt-4 space-y-9">
              {data.examples.map((example) => (
                <Example key={example.id} example={example} />
              ))}
            </ul>
          </section>
        </>
      )}
    </Dialog>
  )
}

function Example({ example }: { example: ClusterDetail['examples'][number] }) {
  const { t, pick, date } = useLanguage()
  const lines: SheetLine[] = example.steps.map((text, i) => ({ text, mark: i + 1 === example.error_step ? 'wrong' : null }))
  return (
    <li>
      <p className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[0.9375rem] text-ink-3">
        <span className="font-semibold text-ink">{example.student}</span>
        <span>{date(example.created_at)}</span>
        {pick(example.topic) && <span>{pick(example.topic)}</span>}
        {example.solved && (
          <span className="flex items-center gap-1 text-green">
            <CircleCheck aria-hidden className="size-4" />
            {t.fixedIt}
          </span>
        )}
      </p>
      <p className="math-scroll mt-1.5 font-medium">
        <MathText>{example.problem_text}</MathText>
      </p>
      <div className="mt-3 rounded-xl ring-1 ring-line">
        <Sheet lines={lines} label={t.yourWorking} />
      </div>
      <p className="mt-2.5 text-ink-2">
        <MathText>{pick(example.summary)}</MathText>
      </p>
      <p className="mt-1 flex items-center gap-1 text-[0.9375rem] text-ink-3">
        {example.verified && <BadgeCheck aria-hidden className="size-4 text-green" />}
        {example.verified ? t.verifiedBadge : t.opinionBadge}
      </p>
    </li>
  )
}

function Plan({ plan }: { plan: ReteachPlan }) {
  const { t } = useLanguage()
  return (
    <div className="space-y-5">
      <div>
        <h3 className="text-lg">{t.planPattern}</h3>
        <p className="mt-1">
          <MathText>{plan.insight}</MathText>
        </p>
      </div>
      <div>
        <h3 className="text-lg">{t.planCause}</h3>
        <p className="mt-1">
          <MathText>{plan.likely_cause}</MathText>
        </p>
      </div>
      <div>
        <h3 className="text-lg">{t.planActivity}</h3>
        <ol className="mt-1 list-decimal space-y-1.5 pl-5 marker:text-ink-3">
          {plan.activity.map((step) => (
            <li key={step}>
              <MathText>{step}</MathText>
            </li>
          ))}
        </ol>
      </div>
      {plan.quick_checks.length > 0 && (
        <div>
          <h3 className="text-lg">{t.planChecks}</h3>
          <p className="text-[0.9375rem] text-ink-3">{t.planChecksNote}</p>
          <ol className="mt-2 list-decimal space-y-3 pl-5 marker:text-ink-3">
            {plan.quick_checks.map((check) => (
              <li key={check.question}>
                <MathText>{check.question}</MathText>
                <details className="mt-1">
                  <summary className="w-fit rounded text-[0.9375rem] font-medium text-pen">{t.showAnswer}</summary>
                  <p className="mt-1">
                    <MathText>{check.answer}</MathText>
                  </p>
                </details>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  )
}
