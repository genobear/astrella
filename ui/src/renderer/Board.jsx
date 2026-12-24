import { memo } from 'react'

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

/** A solved board, drawn from what the engine read off the phone. */
function Board({ board: { grid, colours, stars, level } }) {
  const n = grid.length
  const [thick, thin] = lines(grid)
  const starred = new Set(stars.map(([r, c]) => r * n + c))
  const cells = grid.flatMap((row, r) => row.map((region, c) => ({ r, c, region })))
  return (
    <svg className="board" viewBox={`-0.06 -0.06 ${n + 0.12} ${n + 0.12}`} role="img"
      aria-label={`Solved ${n} by ${n} board. Stars by row: ${grid.map((_, r) =>
        `row ${r + 1}, columns ${stars.filter((s) => s[0] === r).map((s) => s[1] + 1).join(' and ')}`
      ).join('; ')}`} data-level={level}>
      {cells.map(({ r, c, region }) => (
        <rect key={r * n + c} x={c} y={r} width="1.01" height="1.01"
          fill={`rgb(${colours[region]})`} />
      ))}
      <path className="thin" d={thin} />
      {cells.filter(({ r, c }) => !starred.has(r * n + c)).map(({ r, c, region }) => (
        <path key={r * n + c} className="cross" d={`M${c + 0.34} ${r + 0.34}l.32 .32m0-.32l-.32 .32`}
          stroke={`rgb(${colours[region].map((v) => Math.round(v * 0.5))})`} />
      ))}
      <path className="thick" d={thick} />
      <rect className="thick" x="0" y="0" width={n} height={n} rx="0.08" />
      {stars.map(([r, c]) => (
        <g key={r * n + c} transform={`translate(${c + 0.5} ${r + 0.5})`}>
          <polygon className="star" points={star} style={{ animationDelay: `${r * 10}ms` }} />
        </g>
      ))}
    </svg>
  )
}

export default memo(Board)
