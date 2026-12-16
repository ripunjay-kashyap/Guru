/**
 * Turns what people type on a keyboard (`v^2 = u^2 + 2as`, `sqrt(x+1) >= 3`) into LaTeX. Text that reads as
 * prose comes back as null and is shown as it is.
 */

const FUNCTIONS = ['arcsin', 'arccos', 'arctan', 'sinh', 'cosh', 'tanh', 'cosec', 'sin', 'cos', 'tan', 'cot', 'sec', 'csc', 'log', 'ln', 'exp', 'lim', 'det']
const GREEK = ['alpha', 'beta', 'gamma', 'theta', 'lambda', 'omega', 'sigma', 'delta', 'epsilon', 'rho', 'phi', 'tau', 'pi', 'mu', 'nu']
const UNITS = ['km', 'cm', 'mm', 'nm', 'kg', 'mg', 'ms', 'min', 'hr', 'kJ', 'eV', 'kN', 'Pa', 'kPa', 'atm', 'Hz', 'kHz', 'rad', 'mol', 'kW', 'Wb', 'ohm', 'mA', 'mV', 'kV']
const CONNECTORS = ['or', 'and', 'so', 'if', 'for', 'at']
const KNOWN = new Set([...FUNCTIONS, ...GREEK, ...UNITS, ...CONNECTORS, 'sqrt', 'int', 'dx', 'dy', 'dt', 'du', 'dv', 'dθ'])

/** Short words that only appear in sentences. Anchored by a space, so that the `as` in `2as` is left alone. */
const PROSE = /(?:^|\s)(?:let|the|put|use|now|by|is|we|get|in|of|to|its|has|as)(?=\s)/i

export function typedToLatex(text: string): string | null {
  if (!/[=<>≤≥^+*/√∫±]|\d/.test(text)) return null
  const words = text.match(/[A-Za-z]+/g) ?? []
  // `ma`, `mgh` and `2as` are products; longer unknown words are language.
  if (words.some((word) => word.length > 3 && !KNOWN.has(word))) return null
  if (PROSE.test(text) || /\p{Script=Devanagari}/u.test(text)) return null

  let latex = withRoots(text.replace(/[\\{}]/g, ''))
  latex = latex
    .replace(/\^\s*\(([^()]*)\)/g, '^{$1}')
    .replace(/\^\s*(-?\d+(?:\.\d+)?|-?[A-Za-z])/g, '^{$1}')
    .replace(/_\s*(\w+)/g, '_{$1}')
    .replace(/<=|≤/g, '\\le ')
    .replace(/>=|≥/g, '\\ge ')
    .replace(/=>|⇒/g, '\\Rightarrow ')
    .replace(/->|→/g, '\\to ')
    .replace(/\+-|\+\/-|±/g, '\\pm ')
    .replace(/[*×]/g, '\\times ')
    .replace(/·/g, '\\cdot ')
    .replace(/÷/g, '\\div ')
    .replace(/−/g, '-')
    .replace(/°/g, '^{\\circ}')
    .replace(/(\d)\s+(?=(?:m|s|g|h|N|J|W|V|A|K|C|F)\b)/g, '$1\\,')
    .replace(/∫|\bint\b/g, '\\int ')
    .replace(/%/g, '\\%')
    .replace(/#|&|\$/g, '')
  return latex.replace(/(?<![\\A-Za-z])[A-Za-z]{2,}/g, (word) => {
    if (word === 'cosec') return '\\csc '
    if (FUNCTIONS.includes(word) || GREEK.includes(word)) return `\\${word} `
    if (CONNECTORS.includes(word)) return `\\ \\text{${word}}\\ `
    if (UNITS.includes(word)) return `\\,\\mathrm{${word}}`
    return word
  })
}

function withRoots(text: string): string {
  const start = text.search(/sqrt\s*\(|√\s*\(/)
  if (start === -1) return text.replace(/√\s*(\w+)/g, '\\sqrt{$1}')
  const open = text.indexOf('(', start)
  let depth = 0
  for (let i = open; i < text.length; i++) {
    if (text[i] === '(') depth++
    if (text[i] === ')' && --depth === 0) {
      return `${text.slice(0, start)}\\sqrt{${withRoots(text.slice(open + 1, i))}}${withRoots(text.slice(i + 1))}`
    }
  }
  return text
}

export type Segment = { kind: 'text' | 'math'; value: string }

/** Splits text with `$...$` maths into segments. Typed lines without dollar signs are recognised as maths too. */
export function toSegments(source: string): Segment[] {
  if (!source.includes('$')) {
    const latex = typedToLatex(source)
    return [latex === null ? { kind: 'text', value: source } : { kind: 'math', value: latex }]
  }
  const segments: Segment[] = []
  source.split(/\$\$?([^$]+)\$\$?/g).forEach((value, i) => {
    if (value) segments.push({ kind: i % 2 ? 'math' : 'text', value })
  })
  return segments
}

/** `m/s^2` in a sentence, outside any marked maths, as m/s². */
export function raisePowers(text: string): string {
  return text.replace(/\^(-?\d+)(?!\.\d)/g, (_, power: string) => power.replace(/./g, (c) => '⁻⁰¹²³⁴⁵⁶⁷⁸⁹'.charAt('-0123456789'.indexOf(c))))
}

const SYMBOLS: Record<string, string> = {
  times: '×', cdot: '·', div: '÷', pm: '±', le: '≤', leq: '≤', ge: '≥', geq: '≥', ne: '≠', neq: '≠',
  Rightarrow: '⇒', implies: '⇒', therefore: '∴', to: '→', rightarrow: '→', infty: '∞', int: '∫', circ: '°', degree: '°',
  alpha: 'α', beta: 'β', gamma: 'γ', theta: 'θ', lambda: 'λ', omega: 'ω', sigma: 'σ', delta: 'δ', Delta: 'Δ', rho: 'ρ', phi: 'φ', tau: 'τ', pi: 'π', mu: 'μ', nu: 'ν',
}

/** The reverse of `typedToLatex`, so that nobody has to edit LaTeX. Null when the maths has no simple typed form. */
function latexToTyped(latex: string): string | null {
  let text = latex
    .replace(/\\(?:left|right|displaystyle)(?![A-Za-z])|\\!/g, '')
    .replace(/\\[,;: ]|~|\\q?quad(?![A-Za-z])/g, ' ')
    .replace(/\\([A-Za-z]+)/g, (command, name: string) => (FUNCTIONS.includes(name) ? name : (SYMBOLS[name] ?? command)))
  for (let before = ''; before !== text; ) {
    before = text
    text = text
      .replace(/\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}/g, '$1')
      .replace(/\\sqrt\{([^{}]*)\}/g, 'sqrt($1)')
      .replace(/\^\{([^{}]*)\}/g, (_, power: string) => (/^(?:-?\d+|[A-Za-z]|°)$/.test(power) ? `^${power}` : `^(${power})`))
      .replace(/_\{(\w+)\}/g, '_$1')
      .replace(/\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}/g, (match: string, top: string, bottom: string, at: number, all: string) => {
        const fraction = `${bracketed(top)}/${bracketed(bottom)}`
        // `1/2x` could be read two ways, so a fraction that touches something gets its own brackets.
        const touches = /[\w)]\s*$/.test(all.slice(0, at)) || /^\s*[A-Za-z(\\]/.test(all.slice(at + match.length))
        return touches ? `(${fraction})` : fraction
      })
  }
  if (/[\\{}]/.test(text)) return null
  return text.replace(/\^°/g, '°').replace(/\s+/g, ' ').trim()
}

const bracketed = (part: string) => (/^(?:[\d.]+|\p{L})$/u.test(part) ? part : `(${part})`)

/** What to show in a text box for something that was read from a photo. */
export function toEditable(source: string): string {
  if (!source.includes('$')) return source
  const segments = toSegments(source)
  if (segments.length === 1 && segments[0]) return latexToTyped(segments[0].value) ?? source
  return segments
    .map(({ kind, value }) => {
      if (kind === 'text') return value
      const typed = latexToTyped(value)?.replace(/\^2(?!\d)/g, '²').replace(/\^3(?!\d)/g, '³')
      // Inside a sentence, maths that needs real typesetting stays marked as maths.
      return typed && !/[\^_∫]|sqrt|[\d)]\/|\/[\d(]/.test(typed) ? typed : `$${value}$`
    })
    .join('')
}
