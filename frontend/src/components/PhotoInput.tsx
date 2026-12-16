import { ImagePlus, Trash2 } from 'lucide-react'
import { useEffect, useId, useMemo, useState, type DragEvent } from 'react'
import { ApiError } from '../lib/api'
import { useLanguage } from '../lib/language'
import { preparePhoto } from '../lib/photo'
import { ErrorNote, Spinner } from './ui'

const ACCEPT = 'image/jpeg,image/png,image/webp'

interface PhotoInputProps {
  label: string
  alt: string
  value: Blob | null
  onChange: (photo: Blob | null) => void
}

export function PhotoInput({ label, alt, value, onChange }: PhotoInputProps) {
  const { t } = useLanguage()
  const id = useId()
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const url = useObjectUrl(value)

  const accept = async (file: Blob | undefined | null) => {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      onChange(await preparePhoto(file))
    } catch {
      setError(new ApiError(422, 'bad_image'))
    } finally {
      setBusy(false)
    }
  }
  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    setOver(false)
    void accept(event.dataTransfer.files[0])
  }

  if (url) {
    return (
      <div className="relative">
        <img src={url} alt={alt} className="max-h-72 w-full rounded-xl border border-line bg-sunk object-contain" />
        <button
          type="button"
          onClick={() => onChange(null)}
          className="pressable absolute top-2 right-2 flex h-9 items-center gap-1.5 rounded-lg bg-ink px-3 text-[0.9375rem] font-medium text-sheet"
        >
          <Trash2 aria-hidden className="size-4" />
          {t.removePhoto}
        </button>
      </div>
    )
  }
  return (
    <div>
      <div
        onDragOver={(event) => {
          event.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={`relative grid min-h-44 place-items-center rounded-xl border-2 border-dashed px-4 py-6 text-center transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-pen ${over ? 'border-pen bg-pen-wash' : 'border-line bg-sunk hover:border-ink-3'}`}
      >
        <label htmlFor={id} className="absolute inset-0 rounded-xl">
          <span className="sr-only">{label}</span>
        </label>
        <input
          id={id}
          type="file"
          accept={ACCEPT}
          disabled={busy}
          className="sr-only"
          onChange={(event) => {
            void accept(event.target.files?.[0])
            event.target.value = ''
          }}
        />
        <div aria-hidden className="pointer-events-none">
          {busy ? <Spinner className="mx-auto size-7 text-pen" /> : <ImagePlus className="mx-auto size-7 text-pen" strokeWidth={1.75} />}
          <p className="mt-2 font-semibold">{over ? t.dropHere : t.addPhoto}</p>
          <p className="mt-0.5 text-[0.9375rem] text-ink-3">{t.photoHow}</p>
        </div>
      </div>
      <ErrorNote error={error} className="mt-2" />
    </div>
  )
}

function useObjectUrl(blob: Blob | null): string | null {
  const url = useMemo(() => (blob ? URL.createObjectURL(blob) : null), [blob])
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url)
    },
    [url],
  )
  return url
}
