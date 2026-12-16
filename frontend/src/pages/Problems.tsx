import { Link } from 'react-router'
import { Button, buttonClass } from '../components/ui'
import { useLanguage } from '../lib/language'
import { useTitle } from '../lib/session'

export function NotFound() {
  const { t } = useLanguage()
  useTitle(t.notFoundTitle)
  return (
    <div className="mx-auto max-w-md py-24 text-center">
      <h1 className="text-3xl">{t.notFoundTitle}</h1>
      <p className="mt-3 text-ink-2">{t.notFoundBody}</p>
      <Link to="/" className={`${buttonClass()} mt-6`}>
        {t.goHome}
      </Link>
    </div>
  )
}

export function Crash() {
  const { t } = useLanguage()
  return (
    <div className="mx-auto max-w-md px-4 py-24 text-center">
      <h1 className="text-3xl">{t.crashTitle}</h1>
      <p className="mt-3 text-ink-2">{t.crashBody}</p>
      <Button className="mt-6" onClick={() => window.location.reload()}>
        {t.reload}
      </Button>
    </div>
  )
}
