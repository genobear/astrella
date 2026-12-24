import { memo } from 'react'

const CROSS = 1
export const STAR = 2                               // as in src/play.py

/** When the wave of a celebration, from the last star, reaches this cell: 55 ms for each cell. */
export const reached = (from, r, c) => Math.hypot(r - from[0], c - from[1]) * 55

const star = Array.from({ length: 10 }, (_, i) => {
  const reach = i % 2 ? 0.19 : 0.43
  const angle = -Math.PI / 2 + (i * Math.PI) / 5
  return `${(reach * Math.cos(angle)).toFixed(3)},${(0.02 + reach * Math.sin(angle)).toFixed(3)}`
}).join(' ')

/** The lines between regions, and the thin ones inside them, as two paths. */
function lines(grid) {
  let thick = '', thin = ''
  grid.forEach((row, r) => row.forEach((region, c) => {
    if (c) {
      const line = `M${c} ${r}v1`
      if (region === row[c - 1]) thin += line
      else thick += line
    }
    if (r) {
      const line = `M${c} ${r}h1`
      if (region === grid[r - 1][c]) thin += line
      else thick += line
    }
  }))
  return [thick, thin]
}

/** A board as the engine read it off the phone: with these marks on it, or solved without any.
 *  `wave` is the cell a celebration spreads from, while there is one. */
function Board({ board: { grid, colours, stars: answer }, marks, wave }) {
  const n = grid.length
  const [thick, thin] = lines(grid)
  const solved = new Set(answer.map(([r, c]) => r * n + c))
  const cells = grid.flatMap((row, r) => row.map((region, c) => ({
    r, c, region, mark: marks ? marks[r]?.[c] : solved.has(r * n + c) ? STAR : CROSS
  })))
  const stars = cells.filter(({ mark }) => mark === STAR)
  const rows = grid.map((_, r) => stars.filter((s) => s.r === r).map((s) => s.c + 1))
    .map((columns, r) => columns.length && `row ${r + 1}, columns ${columns.join(' and ')}`)
  return (
    <svg className={wave ? 'board party' : 'board'} role="img"
      viewBox={`-0.06 -0.06 ${n + 0.12} ${n + 0.12}`}
      aria-label={`${marks ? 'Live' : 'Solved'} ${n} by ${n} board. Stars by row: ${
        rows.filter(Boolean).join('; ') || 'none yet'}`}>
      <g className="ground">
        {cells.map(({ r, c, region }) => (
          <rect key={r * n + c} x={c} y={r} width="1.01" height="1.01"
            fill={`rgb(${colours[region]})`} />
        ))}
        <path className="thin" d={thin} />
        {cells.filter(({ mark }) => mark === CROSS).map(({ r, c, region }) => (
          <path key={r * n + c} className="cross" d={`M${c + 0.34} ${r + 0.34}l.32 .32m0-.32l-.32 .32`}
            stroke={`rgb(${colours[region].map((v) => Math.round(v * 0.5))})`} />
        ))}
        <path className="thick" d={thick} />
        <rect className="thick" x="0" y="0" width={n} height={n} rx="0.08" />
      </g>
      {stars.map(({ r, c }) => (
        <g key={r * n + c} transform={`translate(${c + 0.5} ${r + 0.5})`}>
          <polygon className="star" points={star} style={wave
            ? { '--wave': `${reached(wave, r, c)}ms` }
            : marks ? null : { animationDelay: `${r * 10}ms` }} />
        </g>
      ))}
    </svg>
  )
}

export default memo(Board)
