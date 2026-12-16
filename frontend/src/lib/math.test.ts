import { describe, expect, it } from 'vitest'
import { raisePowers, toEditable, toSegments, typedToLatex } from './math'

describe('typedToLatex', () => {
  it.each([
    ['v^2 = u^2 + 2as', 'v^{2} = u^{2} + 2as'],
    ['x^10 + x^-2', 'x^{10} + x^{-2}'],
    ['2^(n+1)', '2^{n+1}'],
    ['sqrt(x+1) >= 3', '\\sqrt{x+1} \\ge  3'],
    ['sqrt(1+sqrt(2))', '\\sqrt{1+\\sqrt{2}}'],
    ['sin(30) = 1/2', '\\sin (30) = 1/2'],
    ['x = 2 or x = 3', 'x = 2 \\ \\text{or}\\  x = 3'],
  ])('%s', (typed, latex) => {
    expect(typedToLatex(typed)).toBe(latex)
  })

  it.each(['Divide both sides by x', 'let u = x', 'Force along the incline', 'दोनों पक्षों को 2 से भाग दें', 'Therefore'])('leaves prose alone: %s', (text) => {
    expect(typedToLatex(text)).toBeNull()
  })
})

describe('toSegments', () => {
  it('splits marked maths from text', () => {
    expect(toSegments('So $x = 2$ works')).toEqual([
      { kind: 'text', value: 'So ' },
      { kind: 'math', value: 'x = 2' },
      { kind: 'text', value: ' works' },
    ])
  })
})

describe('raisePowers', () => {
  it.each([
    ['Find the roots of x^2 - 7x + 12 = 0', 'Find the roots of x² - 7x + 12 = 0'],
    ['9.8 m s^-2', '9.8 m s⁻²'],
    ['10^12 but x^n and x^1.5', '10¹² but x^n and x^1.5'],
  ])('%s', (text, shown) => {
    expect(raisePowers(text)).toBe(shown)
  })
})

describe('toEditable', () => {
  it.each([
    [String.raw`$0 = 72^2 + 2 \times a \times 50$`, '0 = 72^2 + 2 × a × 50'],
    [String.raw`$a = -51.84\text{ m/s}^2$`, 'a = -51.84 m/s^2'],
    [String.raw`$x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}$`, 'x = (-b ± sqrt(b^2-4ac))/(2a)'],
    [String.raw`$s = \frac{1}{2}at^{2}$`, 's = (1/2)at^2'],
    [String.raw`$\sin^2\theta + x^{n+1} = 45^\circ$`, 'sin^2θ + x^(n+1) = 45°'],
    [String.raw`A car at $72\text{ km/h}$ slows at $2\text{ m/s}^2$.`, 'A car at 72 km/h slows at 2 m/s².'],
    [String.raw`Solve $\frac{x}{2} = 3$ for $x$`, String.raw`Solve $\frac{x}{2} = 3$ for x`],
    [String.raw`$\begin{pmatrix}1\end{pmatrix}$`, String.raw`$\begin{pmatrix}1\end{pmatrix}$`],
    ['v^2 = u^2', 'v^2 = u^2'],
  ])('%s', (source, typed) => {
    expect(toEditable(source)).toBe(typed)
  })
})
