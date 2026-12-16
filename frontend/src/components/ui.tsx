import { ChevronDown, CircleAlert, LoaderCircle, X } from 'lucide-react'
import {
  useEffect,
  useId,
  useRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react'
import { useLanguage } from '../lib/language'

type Variant = 'primary' | 'secondary' | 'quiet' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-fg text-on-fg hover:opacity-90',
  secondary: 'bg-sheet text-fg border border-line hover:border-ink-3 hover:bg-sunk',
  quiet: 'text-ink-2 hover:text-ink hover:bg-pen-wash',
  danger: 'bg-red text-sheet hover:opacity-90',
}

export function buttonClass(variant: Variant = 'primary', small = false) {
  const size = small ? 'h-9 px-4 text-[0.9375rem] gap-1.5' : 'h-11 px-5 gap-2'
  return `pressable inline-flex items-center justify-center rounded-full font-medium whitespace-nowrap disabled:opacity-50 ${size} ${VARIANTS[variant]}`
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  small?: boolean
  busy?: boolean
}

export function Button({ variant = 'primary', small, busy, children, className = '', disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={`${buttonClass(variant, small)} ${className}`}
      disabled={(disabled ?? false) || busy}
      aria-busy={busy}
      {...rest}
    >
      {busy && <Spinner />}
      {children}
    </button>
  )
}

export function Spinner({ className = 'size-4' }: { className?: string }) {
  return <LoaderCircle aria-hidden className={`${className} shrink-0 animate-spin [animation-duration:700ms]`} />
}

const CONTROL =
  'w-full rounded-2xl border border-line bg-sheet px-4 text-ink placeholder:text-ink-3 transition-colors hover:border-ink-3 aria-invalid:border-red'

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  hint?: string
  error?: string
  trailing?: ReactNode
}

export function Field({ label, hint, error, trailing, className = '', ...input }: FieldProps) {
  const id = useId()
  const note = error ?? hint
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-[0.9375rem] font-semibold">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          className={`${CONTROL} h-11 ${trailing ? 'pr-12' : ''}`}
          aria-invalid={error ? true : undefined}
          aria-describedby={note ? `${id}-note` : undefined}
          {...input}
        />
        {trailing && <div className="absolute inset-y-0 right-1 flex items-center">{trailing}</div>}
      </div>
      {note && (
        <p id={`${id}-note`} className={`mt-1.5 text-[0.9375rem] ${error ? 'text-red' : 'text-ink-3'}`}>
          {note}
        </p>
      )}
    </div>
  )
}

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  options: { value: string; label: string }[]
  inline?: boolean
}

export function Select({ label, options, inline, className = '', ...rest }: SelectProps) {
  const id = useId()
  return (
    <div className={`${inline ? 'flex items-center gap-2' : ''} ${className}`}>
      <label htmlFor={id} className={inline ? 'text-[0.9375rem] text-ink-2' : 'mb-1.5 block text-[0.9375rem] font-semibold'}>
        {label}
      </label>
      <div className="relative">
        <select id={id} className={`${CONTROL} appearance-none truncate pr-10 ${inline ? 'h-9 w-auto text-[0.9375rem]' : 'h-11'}`} {...rest}>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-ink-3" />
      </div>
    </div>
  )
}

interface SegmentedProps<T extends string> {
  label: string
  value: T
  onChange: (value: T) => void
  options: { value: T; label: ReactNode; lang?: string }[]
  small?: boolean
  disabled?: boolean
  className?: string
}

/** A radio group that looks like a switch. Arrow keys work because the inputs are real radios. */
export function Segmented<T extends string>({ label, value, onChange, options, small, disabled, className = '' }: SegmentedProps<T>) {
  const name = useId()
  return (
    <fieldset disabled={disabled} className={`inline-flex rounded-full bg-sunk p-1 ring-1 ring-line ring-inset ${disabled ? 'opacity-60' : ''} ${className}`}>
      <legend className="sr-only">{label}</legend>
      {options.map((option) => (
        <label
          key={option.value}
          lang={option.lang}
          className={`pressable relative flex flex-1 items-center justify-center gap-1.5 rounded-full px-3.5 font-medium whitespace-nowrap has-focus-visible:outline-2 has-focus-visible:outline-fg has-focus-visible:outline-offset-2 ${disabled ? 'cursor-wait' : 'cursor-pointer'} ${small ? 'h-8 text-[0.875rem]' : 'h-10'} ${option.value === value ? 'bg-fg text-on-fg' : 'text-ink-2 hover:text-ink'}`}
        >
          <input
            type="radio"
            name={name}
            disabled={disabled}
            className={`absolute inset-0 opacity-0 ${disabled ? 'cursor-wait' : 'cursor-pointer'}`}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  )
}

export function ErrorNote({ error, children, className = '' }: { error?: unknown; children?: ReactNode; className?: string }) {
  const { errorText } = useLanguage()
  if (!error && !children) return null
  return (
    <div role="alert" className={`flex items-start gap-2.5 rounded-lg bg-red-wash px-3.5 py-2.5 text-red ${className}`}>
      <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
      <div className="min-w-0">{children ?? errorText(error)}</div>
    </div>
  )
}

export function LoadFailure({ error, retry }: { error: unknown; retry: () => void }) {
  const { t, errorText } = useLanguage()
  return (
    <div role="alert" className="mx-auto max-w-md py-20 text-center">
      <p className="text-lg text-ink-2">{errorText(error)}</p>
      <Button variant="secondary" className="mt-5" onClick={retry}>
        {t.tryAgain}
      </Button>
    </div>
  )
}

interface DialogProps {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  side?: boolean
}

/** Built on the native dialog, which handles focus, Escape and the page behind it. */
export function Dialog({ open, onClose, title, children, side }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const { t } = useLanguage()
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (open && dialog && !dialog.open) {
      dialog.showModal()
      // Left alone, the browser picks the close button.
      dialog.querySelector('input')?.focus()
    }
    if (!open && dialog?.open) dialog.close()
  }, [open])

  const shape = side
    ? 'mr-0 ml-auto h-dvh max-h-none w-full max-w-2xl sm:rounded-l-[var(--radius-2xs)] starting:open:translate-x-8'
    : 'm-auto w-[calc(100%-2rem)] max-w-md rounded-[var(--radius-2xs)] starting:open:scale-[0.97]'
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
      className={`overflow-hidden bg-sheet p-0 text-ink shadow-[var(--shadow-xs)] transition-[opacity,transform] duration-200 ease-out open:opacity-100 starting:open:opacity-0 ${shape}`}
    >
      {open && (
        <div className={`flex flex-col ${side ? 'h-full' : ''}`}>
          <header className="flex items-start justify-between gap-4 px-6 pt-5 pb-3">
            <h2 id={titleId} className="text-xl">
              {title}
            </h2>
            <button type="button" onClick={onClose} aria-label={t.close} className="pressable -mr-2 rounded-lg p-2 text-ink-2 hover:bg-sunk">
              <X aria-hidden className="size-5" />
            </button>
          </header>
          <div className={`px-6 pb-6 ${side ? 'flex-1 overflow-y-auto overscroll-contain' : ''}`}>{children}</div>
        </div>
      )}
    </dialog>
  )
}

interface ConfirmProps {
  open: boolean
  onClose: () => void
  title: string
  body: string
  action: string
  onConfirm: () => void
  busy?: boolean
  error?: unknown
}

export function Confirm({ open, onClose, title, body, action, onConfirm, busy, error }: ConfirmProps) {
  const { t } = useLanguage()
  return (
    <Dialog open={open} onClose={onClose} title={title}>
      <p className="text-ink-2">{body}</p>
      <ErrorNote error={error} className="mt-4" />
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>
          {t.cancel}
        </Button>
        <Button variant="danger" onClick={onConfirm} busy={busy}>
          {action}
        </Button>
      </div>
    </Dialog>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div aria-hidden className={`skeleton ${className}`} />
}

/** Announces loading to screen readers while the skeleton shows it to everyone else. */
export function Loading({ children }: { children: ReactNode }) {
  const { t } = useLanguage()
  return (
    <div role="status">
      <span className="sr-only">{t.loading}</span>
      {children}
    </div>
  )
}
