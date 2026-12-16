import { useEffect, useState, type CSSProperties } from 'react'

const IS_TEST = import.meta.env.MODE === 'test'

let lightLeafUrl = '/logo.png'
let darkLeafUrl = '/logo-dark.png'
let baked = false

/**
 * Pre-renders each clover logo PNG onto a high-res canvas with a soft drop-shadow
 * so large tumbling leaves animate smoothly without per-frame filter cost.
 */
function ensureBakedLeaves() {
  if (baked || IS_TEST || typeof document === 'undefined') return
  baked = true

  const bake = (src: string, onDone: (url: string) => void) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      const size = 240
      const pad = 36
      const canvas = document.createElement('canvas')
      canvas.width = size + pad * 2
      canvas.height = size + pad * 2
      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.shadowColor = 'rgba(0, 0, 0, 0.24)'
      ctx.shadowBlur = 26
      ctx.shadowOffsetX = 0
      ctx.shadowOffsetY = 12
      ctx.drawImage(img, pad, pad, size, size)
      canvas.toBlob((blob) => {
        if (blob) onDone(URL.createObjectURL(blob))
      }, 'image/png')
    }
    img.src = src
  }

  bake('/logo.png', (url) => {
    lightLeafUrl = url
  })
  bake('/logo-dark.png', (url) => {
    darkLeafUrl = url
  })
}

let activeCleanup: (() => void) | null = null

/**
 * Plays a slow, eased screen-covering clover cascade (`useDarkLeaves`: black clovers
 * for light mode, white clovers for dark mode), launches a wind gust, and then swaps
 * & slowly fades in the target theme. Re-tapping mid-transition cleanly restarts it.
 */
export function runCloverTransition(onFlip: () => void, useDarkLeaves: boolean) {
  if (IS_TEST || typeof window === 'undefined' || typeof document === 'undefined') {
    onFlip()
    return
  }

  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    onFlip()
    return
  }

  if (activeCleanup) {
    activeCleanup()
    activeCleanup = null
  }

  ensureBakedLeaves()

  const root = document.documentElement
  const overlay = document.createElement('div')
  overlay.className = 'theme-transition'
  overlay.setAttribute('aria-hidden', 'true')
  document.body.appendChild(overlay)

  const vw = window.innerWidth
  const vh = window.innerHeight
  const leafSrc = useDarkLeaves ? darkLeafUrl : lightLeafUrl
  const viewportScale = Math.max(0.75, Math.min(1.25, vw / 1280))

  const pickUnevenSize = () => {
    const roll = Math.random()
    let base: number
    if (roll < 0.3) {
      base = 115 + Math.random() * 55
    } else if (roll < 0.72) {
      base = 180 + Math.random() * 85
    } else {
      base = 270 + Math.random() * 105
    }
    return Math.round(base * viewportScale)
  }

  const cols = 8
  const rows = 6
  const leaves: HTMLElement[] = []

  const addLeaf = (x: number, y: number, delay: number, size: number) => {
    const el = document.createElement('div')
    el.className = 'clover-leaf'
    el.style.width = `${size}px`
    el.style.height = `${size}px`
    el.style.left = `${x - size / 2}px`
    el.style.top = `${y - size / 2}px`

    const startScale = (0.86 + Math.random() * 0.44).toFixed(2)
    const endScale = (0.88 + Math.random() * 0.42).toFixed(2)
    const r0 = Math.round((Math.random() - 0.5) * 240)
    const r1 = r0 + Math.round((Math.random() - 0.5) * 140)
    const swayX = Math.round((Math.random() - 0.5) * 90)
    const fallMs = Math.round(680 + Math.random() * 380)

    el.style.setProperty('--s0', startScale)
    el.style.setProperty('--s1', endScale)
    el.style.setProperty('--r0', `${r0}deg`)
    el.style.setProperty('--r1', `${r1}deg`)
    el.style.setProperty('--fall-x', `${swayX}px`)
    el.style.setProperty('--fall-ms', `${fallMs}ms`)
    el.style.setProperty('--delay', `${Math.round(delay)}ms`)

    const img = document.createElement('img')
    img.src = leafSrc
    img.alt = ''
    el.appendChild(img)
    overlay.appendChild(el)
    leaves.push(el)
  }

  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const jitterX = (Math.random() - 0.5) * (vw / cols) * 0.85
      const jitterY = (Math.random() - 0.5) * (vh / rows) * 0.85
      const x = (((col + 0.5) / cols) * 1.08 - 0.04) * vw + jitterX
      const y = (((row + 0.5) / rows) * 1.08 - 0.04) * vh + jitterY
      const delay = row * 42 + col * 20 + Math.random() * 110
      addLeaf(x, y, delay, pickUnevenSize())
    }
  }

  for (let i = 0; i < 64; i++) {
    const x = Math.random() * (vw + 120) - 60
    const y = Math.random() * (vh + 120) - 60
    const delay = 70 + Math.random() * 320
    addLeaf(x, y, delay, pickUnevenSize())
  }

  let cancelled = false
  const timers: number[] = []

  const cleanup = () => {
    if (cancelled) return
    cancelled = true
    for (const timer of timers) {
      window.clearTimeout(timer)
    }
    root.classList.remove('theme-switching', 'mode-preparing', 'mode-revealing')
    overlay.remove()
    if (activeCleanup === cleanup) {
      activeCleanup = null
    }
  }

  activeCleanup = cleanup

  requestAnimationFrame(() => {
    if (cancelled) return
    requestAnimationFrame(() => {
      if (cancelled) return
      for (const el of leaves) {
        el.classList.add('fallen')
      }
    })
  })

  timers.push(
    window.setTimeout(() => {
      if (cancelled) return
      root.classList.add('mode-preparing')
    }, 840),
  )

    // Gentle slow wind gust starts sweeping the clover blanket across the screen.
    timers.push(
      window.setTimeout(() => {
        if (cancelled) return
        const ribbonCount = 5
        for (let i = 0; i < ribbonCount; i++) {
          const ribbon = document.createElement('div')
          ribbon.className = 'wind-ribbon'
          const y = ((i + 0.5) / ribbonCount) * vh + (Math.random() - 0.5) * 80
          const sweepMs = Math.round(2200 + Math.random() * 600)
          ribbon.style.top = `${y}px`
          ribbon.style.setProperty('--sweep-ms', `${sweepMs}ms`)
          ribbon.style.setProperty('--wind-delay', `${i * 150}ms`)
          overlay.appendChild(ribbon)
          requestAnimationFrame(() => ribbon.classList.add('sweep'))
        }

        for (let i = 0; i < 28; i++) {
          const streak = document.createElement('div')
          streak.className = 'wind-streak'
          const y = Math.random() * vh
          const w = Math.round(180 + Math.random() * 320)
          const sweepMs = Math.round(1900 + Math.random() * 650)
          streak.style.top = `${y}px`
          streak.style.width = `${w}px`
          streak.style.setProperty('--sweep-ms', `${sweepMs}ms`)
          streak.style.setProperty('--wind-delay', `${Math.round(Math.random() * 480)}ms`)
          overlay.appendChild(streak)
          requestAnimationFrame(() => streak.classList.add('sweep'))
        }

        for (const el of leaves) {
          const top = parseFloat(el.style.top || '0')
          const yFactor = top / Math.max(vh, 1)
          const blowDelay = Math.round(yFactor * 360 + Math.random() * 380)
          const blowMs = Math.round(2100 + Math.random() * 750)
          const blowY = Math.round((Math.random() - 0.52) * 340)
          const r2 = Math.round(220 + Math.random() * 380)
          el.style.setProperty('--blow-delay', `${blowDelay}ms`)
          el.style.setProperty('--blow-ms', `${blowMs}ms`)
          el.style.setProperty('--blow-y', `${blowY}px`)
          el.style.setProperty('--r2', `${r2}deg`)
          el.classList.add('blown')
        }
      }, 1160),
    )

    timers.push(
      window.setTimeout(() => {
        if (cancelled) return
        root.classList.add('theme-switching')
        onFlip()
        requestAnimationFrame(() => {
          if (cancelled) return
          requestAnimationFrame(() => {
            if (cancelled) return
            root.classList.remove('mode-preparing')
            root.classList.add('mode-revealing')
          })
        })
      }, 1780),
    )

    timers.push(
      window.setTimeout(() => {
        cleanup()
      }, 4950),
    )
}

/**
 * Full-screen splash preloader: rotates while descending smoothly to center,
 * shrinks the circular backdrop completely, and softly fades away.
 */
export function CloverSplash() {
  const [phase, setPhase] = useState<'active' | 'fading' | 'done'>(() => {
    if (IS_TEST || typeof window === 'undefined') return 'done'
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return 'done'
    return 'active'
  })
  const [stage, setStage] = useState<'init' | 'arrive' | 'fade'>('init')
  const [logoStyle, setLogoStyle] = useState<CSSProperties>(() => ({
    opacity: 0,
    transform: 'translate3d(0px, -170px, 0px) rotate(0deg) scale(0.72)',
  }))
  const [backdropClip, setBackdropClip] = useState<string | null>(null)
  const [backdropOpacity, setBackdropOpacity] = useState<string | null>(null)

  useEffect(() => {
    if (phase === 'done') return

    ensureBakedLeaves()

    const timers: number[] = []
    let rafOuter = 0
    let rafInner = 0
    const maxR = Math.ceil(Math.hypot(window.innerWidth, window.innerHeight) / 2) + 24

    timers.push(
      window.setTimeout(() => {
        setBackdropClip(`circle(${maxR}px at 50% 50%)`)
      }, 16),
    )

    // Step 1: Smoothly descend to center while rotating (`0deg -> 360deg`).
    rafOuter = requestAnimationFrame(() => {
      rafInner = requestAnimationFrame(() => {
        setStage('arrive')
        setLogoStyle({
          opacity: 1,
          transform: 'translate3d(0px, 0px, 0px) rotate(360deg) scale(1)',
        })
      })
    })

    // Step 2: Shrink the circular backdrop completely while centered.
    timers.push(
      window.setTimeout(() => {
        setPhase('fading')
        setBackdropClip('circle(0px at 50% 50%)')
      }, 1320),
    )

    // Fade splash logo & closed backdrop away cleanly after shrink completes.
    timers.push(
      window.setTimeout(() => {
        setStage('fade')
        setBackdropOpacity('0')
        setLogoStyle({
          opacity: 0,
          transform: 'translate3d(0px, 0px, 0px) rotate(360deg) scale(0.9)',
        })
      }, 2280),
    )

    timers.push(
      window.setTimeout(() => {
        setPhase('done')
      }, 2820),
    )

    return () => {
      cancelAnimationFrame(rafOuter)
      cancelAnimationFrame(rafInner)
      for (const timer of timers) {
        window.clearTimeout(timer)
      }
    }
    // Run once on initial mount only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (phase === 'done') return null

  return (
    <div className={`splash-overlay ${phase === 'fading' ? 'fading' : ''}`} aria-hidden="true">
      <div
        className="splash-backdrop"
        style={{
          clipPath: backdropClip ?? undefined,
          opacity: backdropOpacity ?? undefined,
        }}
      />
      <div className={`splash-logo stage-${stage}`} style={logoStyle}>
        <img src="/logo.png" alt="" className="splash-img splash-img-white" />
        <img src="/logo-dark.png" alt="" className="splash-img splash-img-dark" />
      </div>
    </div>
  )
}
