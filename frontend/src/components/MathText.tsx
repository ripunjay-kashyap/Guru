import katex from 'katex'
import { memo } from 'react'
import { raisePowers, toSegments } from '../lib/math'

function render(latex: string): string | null {
  try {
    return katex.renderToString(latex, { throwOnError: true, strict: false, trust: false, maxExpand: 200, maxSize: 20 })
  } catch {
    return null
  }
}

/** Plain text with maths in it. KaTeX escapes its input and `trust` is off, so its HTML is safe to insert. */
export const MathText = memo(function MathText({ children }: { children: string }) {
  return toSegments(children).map((segment, i) => {
    const html = segment.kind === 'math' ? render(segment.value) : null
    if (html !== null) return <span key={i} dangerouslySetInnerHTML={{ __html: html }} />
    return <span key={i}>{raisePowers(segment.value)}</span>
  })
})

export const Latex = memo(function Latex({ children }: { children: string }) {
  const html = render(children)
  return html === null ? <code>{children}</code> : <span dangerouslySetInnerHTML={{ __html: html }} />
})
