import { useEffect, useRef, useState } from 'react'
import { STAR, reached } from './Board.jsx'

const LENGTH = 4200                                  // ms, as long as .solved in styles.css
const WORD = 650                                     // ms until the word lands
const GOLD = [255, 200, 87], WHITE = [255, 246, 220]

/** 23.4s, or 1:23 from a minute up. Never rounded up, like a stopwatch. */
function clock(ms) {
  const tenths = Math.floor(ms / 100), seconds = Math.floor(ms / 1000)
  return tenths < 600 ? `${(tenths / 10).toFixed(1)}s`
    : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** The celebration to show now, as { board, from: the last star, took }, or null; and what ends it.
 *  took is how long the board took in ms, or null if it was already begun when it was first seen.
 *  Once per board, and only for a last star placed while watching: not for a board that was already
 *  finished when it was first seen, or that is read differently as the game fades it out. */
export function useCelebration(board, marks, watching) {
  const game = useRef({})
  const [party, setParty] = useState(null)
  useEffect(() => {
    if (game.current.board !== board) game.current = { board }
    const now = game.current
    if (!board || !marks || now.over) return
    now.fresh ??= !marks.flat().some(Boolean)
    const missing = board.stars.filter(([r, c]) => marks[r]?.[c] !== STAR)
    const placed = marks.flat().filter((mark) => mark === STAR).length
    if (missing.length || placed !== board.stars.length) {
      now.last = missing[0] ?? now.last ?? board.stars[0]
      return
    }
    now.over = true
    if (now.last && watching) {
      setParty({ board, from: now.last, took: now.fresh ? Date.now() - board.began * 1000 : null })
    }
  }, [board, marks])
  useEffect(() => { if (!watching) setParty(null) }, [watching])
  return [watching && party?.board === board ? party : null, () => setParty(null)]
}

/** Sparks over the whole window, and the word over the board, which has to be beside this. */
export default function Celebration({ party: { board, from, took }, end }) {
  const canvas = useRef(null)
  const time = took === null ? '' : clock(took)
  useEffect(() => {
    const timer = setTimeout(end, LENGTH)
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const stop = still ? null : sparks(canvas.current, board, from)
    return () => {
      clearTimeout(timer)
      stop?.()
    }
  }, [])
  return (
    <>
      <canvas className="sparks" ref={canvas} aria-hidden="true" />
      <div className="solved" role="status" aria-label={`Solved! ${time}`}>
        <p aria-hidden="true">
          {[...'Solved!'].map((letter, i) => (
            <span key={i} style={{ animationDelay: `${WORD + i * 45}ms` }}>{letter}</span>
          ))}
          {time && <small>{time}</small>}
        </p>
      </div>
    </>
  )
}

const between = (low, high) => low + Math.random() * (high - low)
const pick = (list) => list[Math.floor(Math.random() * list.length)]

/** A soft round glow, drawn once per colour because blurring every spark would be slow. */
function glow(colour) {
  const image = document.createElement('canvas')
  image.width = image.height = 64
  const g = image.getContext('2d')
  const light = g.createRadialGradient(32, 32, 0, 32, 32, 32)
  light.addColorStop(0, `rgba(${WHITE}, 1)`)
  light.addColorStop(0.18, `rgba(${colour}, .85)`)
  light.addColorStop(0.45, `rgba(${colour}, .22)`)
  light.addColorStop(1, `rgba(${colour}, 0)`)
  g.fillStyle = light
  g.fillRect(0, 0, 64, 64)
  return image
}

/** Every star bursts as the wave reaches it, then fireworks go up around the word. -> stop() */
function sparks(canvas, { grid, colours, stars }, from) {
  const g = canvas.getContext('2d')
  const scale = Math.min(2, devicePixelRatio)
  canvas.width = innerWidth * scale
  canvas.height = innerHeight * scale
  g.scale(scale, scale)
  g.lineCap = 'round'

  const box = document.querySelector('.board').getBoundingClientRect()
  const size = Math.min(box.width, box.height), cell = size / grid.length
  const left = box.x + (box.width - size) / 2, top = box.y + (box.height - size) / 2
  const looks = new Map()
  const look = (colour) => {
    if (!looks.has(colour)) looks.set(colour, glow(colour))
    return looks.get(colour)
  }

  let flying = []
  const burst = (x, y, count, speed, life, palette) => {
    for (let i = 0; i < count; i++) {
      const angle = between(0, 2 * Math.PI)
      const fast = speed * size * Math.sqrt(between(0.05, 1))
      const colour = pick(palette)
      flying.push({
        x, y, vx: Math.cos(angle) * fast, vy: Math.sin(angle) * fast - speed * size * 0.15,
        age: 0, life: life * between(0.5, 1), width: size * between(0.0025, 0.006),
        colour, look: look(colour), twinkle: between(0, 6)
      })
    }
  }

  const each = Math.max(8, Math.round(420 / stars.length))       // about as many on any board
  const plan = stars.map(([r, c]) => [reached(from, r, c), () => burst(
    left + (c + 0.5) * cell, top + (r + 0.5) * cell, Math.min(28, each), 0.42, 1.1,
    [colours[grid[r][c]], GOLD, WHITE])])
  const at = (x, y) => [left + x * size, top + y * size]
  plan.push([WORD + 120, () => burst(...at(0.5, 0.5), 170, 1.25, 1.9, [GOLD, GOLD, WHITE])])
  for (const [when, x, y] of [[1150, 0.18, 0.24], [1400, 0.83, 0.2], [1700, 0.74, 0.8],
    [1950, 0.24, 0.77], [2300, 0.5, 0.14]]) {
    const colour = pick(colours)
    plan.push([when, () => burst(...at(x + between(-0.04, 0.04), y + between(-0.04, 0.04)),
      90, 0.8, 1.6, [colour, colour, GOLD, WHITE])])
  }
  plan.sort((a, b) => a[0] - b[0])

  let frame, start, before
  const draw = (now) => {
    start ??= now
    const dt = Math.min(0.05, (now - (before ?? now)) / 1000)    // no leap after a hidden window
    before = now
    while (plan.length && plan[0][0] <= now - start) plan.shift()[1]()

    g.clearRect(0, 0, innerWidth, innerHeight)
    g.globalCompositeOperation = 'lighter'
    const slower = Math.exp(-2.6 * dt)
    flying = flying.filter((s) => (s.age += dt) < s.life)
    for (const s of flying) {
      s.vx *= slower
      s.vy = s.vy * slower + size * 0.55 * dt
      s.x += s.vx * dt
      s.y += s.vy * dt
      const old = s.age / s.life
      const light = (1 - old * old) * (old > 0.5 ? 0.6 + 0.4 * Math.sin(s.age * 38 + s.twinkle) : 1)
      g.globalAlpha = light * 0.8
      g.strokeStyle = `rgb(${s.colour})`
      g.lineWidth = s.width * (1 - old * 0.6)
      g.beginPath()
      g.moveTo(s.x - s.vx * 0.05, s.y - s.vy * 0.05)
      g.lineTo(s.x, s.y)
      g.stroke()
      const wide = s.width * 7 * (1 - old * 0.5)
      g.globalAlpha = light
      g.drawImage(s.look, s.x - wide / 2, s.y - wide / 2, wide, wide)
    }
    if (plan.length || flying.length) frame = requestAnimationFrame(draw)
  }
  frame = requestAnimationFrame(draw)
  return () => cancelAnimationFrame(frame)
}
