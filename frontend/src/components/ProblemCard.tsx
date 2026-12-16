import { useState } from 'react'
import { useLanguage } from '../lib/language'
import type { Worksheet } from '../lib/types'
import { DueChip } from './dashboard'
import { MathText } from './MathText'
import { Dialog } from './ui'

export function ProblemCard({ worksheet }: { worksheet: Worksheet }) {
  const { t, pick } = useLanguage()
  const details = [worksheet.example ? t.example : null, worksheet.assignment?.title, pick(worksheet.topic), worksheet.class_name].filter(Boolean).join(' · ')
  return (
    <section aria-label={t.theProblem}>
      {(details || worksheet.assignment?.due_on) && (
        <div className="mb-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1">
          {details && <p className="text-[0.9375rem] text-ink-3">{details}</p>}
          {worksheet.assignment?.due_on && <DueChip day={worksheet.assignment.due_on} done={worksheet.status === 'solved'} />}
        </div>
      )}
      <div className="flex items-start justify-between gap-5">
        <p className="math-scroll min-w-0 text-xl leading-relaxed font-medium whitespace-pre-line">
          <MathText>{worksheet.problem_text}</MathText>
        </p>
        <Photos worksheet={worksheet} />
      </div>
    </section>
  )
}

export function Photos({ worksheet, large }: { worksheet: Worksheet; large?: boolean }) {
  const { t } = useLanguage()
  const [open, setOpen] = useState<string | null>(null)
  const photos = [
    { url: worksheet.problem_image, alt: t.problemPhotoAlt },
    { url: worksheet.work_image, alt: t.workingPhotoAlt },
  ].filter((photo): photo is { url: string; alt: string } => photo.url !== null)
  if (photos.length === 0) return null
  return (
    <div className={large ? 'space-y-4' : 'flex shrink-0 gap-2'}>
      {photos.map((photo) => (
        <button
          key={photo.url}
          type="button"
          onClick={() => setOpen(photo.url)}
          title={t.openPhoto}
          className="pressable block w-full cursor-zoom-in overflow-hidden rounded-lg border border-line bg-sheet"
        >
          <img src={photo.url} alt={photo.alt} className={large ? 'max-h-[32rem] w-full object-contain' : 'size-16 object-cover'} />
        </button>
      ))}
      <Dialog open={open !== null} onClose={() => setOpen(null)} title={photos.find((photo) => photo.url === open)?.alt ?? ''} side>
        {open && <img src={open} alt={photos.find((photo) => photo.url === open)?.alt} className="w-full rounded-lg border border-line" />}
      </Dialog>
    </div>
  )
}
