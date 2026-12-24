import { ArrowLeft, Minus, Pin, Play, Plus, Settings as Cog, Smartphone, Square } from 'lucide-react'
import { useEffect, useState } from 'react'
import Board, { STAR } from './Board.jsx'
import Celebration, { useCelebration } from './Celebration.jsx'
import Pairing from './Pairing.jsx'
import Settings from './Settings.jsx'

const { tell, listen } = window.engine
const NOTHING = []                                   // no marks read yet
const MOST = 300                                     // where sliders end, as in engine.py
const set = (options) => tell({ do: 'set', ...options })

export default function App() {
  const [state, setState] = useState(null)           // what the engine last said; see engine.py
  const [board, setBoard] = useState(null)
  const [marks, setMarks] = useState(null)           // what is on that board on the phone
  const [crash, setCrash] = useState(null)
  const [versions, setVersions] = useState(null)     // see main/updates.js
  const [paired, setPaired] = useState(null)         // how the last pairing went
  const [page, setPage] = useState(null)             // 'phone' or 'settings', in place of the board
  const [address, setAddress] = useState(null)       // null until typed in: use the saved one

  useEffect(() => {
    const stop = listen((news) => {
      if (news.type === 'state') {
        setState(news)
        setCrash(null)
      } else if (news.type === 'board') {
        setBoard(news)
        setMarks(null)
      } else if (news.type === 'marks') setMarks(news.marks)
      else if (news.type === 'versions') setVersions(news)
      else if (news.type === 'crashed') {
        setCrash(news.problem)
        setState((old) => old && { ...old, running: false })
      } else if (news.type === 'paired') {
        setPaired(news)
        if (!news.problem) setPage((old) => old === 'phone' ? null : old)
      }
    })
    tell({ do: 'hello' })
    return stop
  }, [])

  const live = state?.options.view === 'live'        // the board as it is on the phone right now
  const [party, endParty] = useCelebration(board, marks, live && !page)
  const typed = address ?? state?.options.address ?? ''
  const open = (next) => {
    setPage(next)
    setPaired(null)
  }
  const start = () => tell({ do: 'start', address: typed })

  return (
    <div className="app">
      <header className="titlebar">
        <h1>Astrella {versions?.current}</h1>
        {versions?.next && <Update {...versions} running={state?.running} />}
        <div className="tools">
          {state && (
            <button className="icon" aria-pressed={state.options.on_top} title="Keep on top"
              aria-label="Keep on top" onClick={() => set({ on_top: !state.options.on_top })}>
              <Pin size={15} />
            </button>
          )}
          <button className="icon" aria-expanded={page === 'settings'} title="Settings"
            aria-label="Settings" onClick={() => open(page === 'settings' ? null : 'settings')}>
            <Cog size={15} />
          </button>
        </div>
      </header>

      {crash ? (
        <section className="status" role="alert">
          <span className="light warn" />
          <p>The solver stopped working<small>{crash}</small></p>
          <button className="primary" onClick={() => tell({ do: 'hello' })}>Restart it</button>
        </section>
      ) : (
        <section className="status">
          <span className={`light ${state?.light ?? 'off'}`} />
          <p role="status">{state?.status ?? 'Opening...'}</p>
          <button className="quiet" disabled={!state} onClick={() => open(page ? null : 'phone')}>
            {page ? <ArrowLeft size={16} /> : <Smartphone size={16} />}
            {page ? 'Back' : 'Phone'}
          </button>
          {state?.running
            ? <button className="stop" onClick={() => tell({ do: 'stop' })}>
                <Square size={13} fill="currentColor" />Stop
              </button>
            : <button className="primary" disabled={!state} onClick={start}>
                <Play size={14} fill="currentColor" />Start
              </button>}
        </section>
      )}

      {page === 'settings' ? <Settings versions={versions} running={state?.running} />
        : page === 'phone'
        ? <Pairing result={paired} forget={() => setPaired(null)} address={typed}
            setAddress={setAddress} start={start} />
        : <main className="stage">
            {board
              ? <div className="fit">
                  <Board key={`${live}${JSON.stringify(board.stars)}`} board={board}
                    marks={live ? marks ?? NOTHING : null} wave={party?.from} />
                  {party && <Celebration party={party} end={endParty} />}
                </div>
              : <p className="empty"><Sky />{state?.running
                  ? 'Open a board on the phone' : 'Press Start, and boards appear here'}</p>}
            {state && (
              <footer>
                <Choice name="view" label="What the board shows" value={state.options.view}
                  options={[['solved', 'Solved'], ['live', 'Live']]} />
                {board && <About board={board} marks={marks} live={live} />}
              </footer>
            )}
          </main>}

      {state && !page && <Dock state={state} />}
    </div>
  )
}

/** Restarting would end a game, so while started it only says that closing the app installs it. */
function Update({ next, ready, running }) {
  if (!ready) return <p className="update">Downloading {next}...</p>
  if (running) return <p className="update">{next} installs when you close the app</p>
  return (
    <button className="update" title="Closes the app, installs it and opens it again"
      onClick={() => tell({ do: 'update' })}>Update to {next}</button>
  )
}

function About({ board, marks, live }) {
  const n = board.grid.length
  const placed = marks ? marks.flat().filter((mark) => mark === STAR).length : 0
  return (
    <p>
      <b>{n}×{n}</b><b>{board.level}★</b>
      <span>{live ? `${placed} of ${board.stars.length} stars placed` : board.timing}</span>
    </p>
  )
}

/** Pick one value for an option. */
function Choice({ name, label, value, options, disabled }) {
  return (
    <div className="choice" role="radiogroup" aria-label={label}>
      {options.map(([each, text]) => (
        <label key={each}>
          <input type="radio" name={name} checked={value === each} disabled={disabled}
            onChange={() => set({ [name]: each })} />
          <span>{text}</span>
        </label>
      ))}
    </div>
  )
}

/** The rules of the game as a picture: no two stars touch, one in each row and column. */
function Sky() {
  return (
    <svg className="sky" viewBox="0 0 6 6" aria-hidden="true">
      <path d="M0 0h6v6h-6zM1 0v6M2 0v6M3 0v6M4 0v6M5 0v6M0 1h6M0 2h6M0 3h6M0 4h6M0 5h6" />
      {[1, 3, 5, 0, 2, 4].map((c, r) => (
        <circle key={r} cx={c + 0.5} cy={r + 0.5} r="0.13" style={{ animationDelay: `${c * 0.7}s` }} />
      ))}
    </svg>
  )
}

function Dock({ state: { options, note, finished, running } }) {
  const { auto, mode, think_percent, finger_percent, queue, queue_for, view } = options
  const ranked = queue_for === 'ranked'
  const count = ranked ? 'races' : 'rounds'         // each has its own number to play
  return (
    <section className="dock" aria-label="Playing for you">
      <div className="option">
        <Switch on={auto} change={(on) => set({ auto: on })} label="Auto-solve"
          hint={!auto ? (view === 'live' ? 'Only watches the phone' : 'Only shows the answer')
            : mode === 'fast' ? 'Places the stars straight away' : 'Plays at a person’s pace'} />
        <Choice name="mode" label="How to solve" value={mode} disabled={!auto}
          options={[['fast', 'Fast'], ['natural', 'Natural']]} />
      </div>
      {auto && mode === 'natural' && (
        <Slider name="think_percent" label="Thinking time" saved={think_percent} min={0}
          hint={thinkingHint} />
      )}
      {auto && (
        <Slider name="finger_percent" label="Finger speed" saved={finger_percent} min={50}
          hint={fingerHint} />
      )}
      <div className="option queue">
        <Switch on={queue} change={(on) => set({ queue: on })} label="Auto-queue"
          hint={note ? note.text
            : queue && running ? `${finished} of ${options[count]} played`
              : ranked ? 'Each race changes your ELO' : 'Pays the entry each time'}
          tone={note && (note.good ? 'good' : 'warn')} />
        <Choice name="queue_for" label="What to queue for" value={queue_for} disabled={queue}
          options={[['tournament', 'Tournament'], ['ranked', 'Ranked']]} />
        <Rounds key={count} name={count} label={ranked ? 'How many races' : 'How many tournaments'}
          value={options[count]} locked={queue} />
      </div>
    </section>
  )
}

function Switch({ on, change, label, hint, tone }) {
  return (
    <label className="switch">
      <input type="checkbox" role="switch" checked={on} onChange={(e) => change(e.target.checked)} />
      <i />
      <span>{label}<small className={tone || undefined}>{hint}</small></span>
    </label>
  )
}

/** How long to think when no move is obvious. How many seconds that is depends on the board: see THINK
 *  in play.py. */
const thinkingHint = (value) => !value ? 'Never stops to think'
  : value === 100 ? 'Usual for the board, on hard moves'
    : `${value > 100 ? 'Longer' : 'Shorter'} than usual on hard moves`

/** How quickly the finger gets from one touch to the next: see REACH in play.py. */
const fingerHint = (value) => value === MOST ? 'As fast as the phone can go'
  : value === 100 ? 'Usual pace between taps'
    : `${value > 100 ? 'Quicker' : 'Slower'} than usual between taps`

/** A percentage of what is usual. */
function Slider({ name, label, saved, min, hint }) {
  const [value, setValue] = useState(saved)          // its own, so that dragging never jumps back
  const change = (e) => {
    setValue(Number(e.target.value))
    set({ [name]: Number(e.target.value) })
  }
  return (
    <label className="option slider">
      <span>{label}: {value}%<small>{hint(value)}</small></span>
      <input type="range" min={min} max={MOST} step="10" value={value} onChange={change}
        aria-label={label} aria-valuetext={`${value}%. ${hint(value)}`} />
    </label>
  )
}

function Rounds({ name, label, value, locked }) {
  const [typing, setTyping] = useState(null)
  const finish = () => {
    if (/^\d+$/.test(typing ?? '')) set({ [name]: Number(typing) })
    setTyping(null)
  }
  return (
    <div className="rounds" role="group" aria-label={label}>
      <button aria-label="One fewer" disabled={locked || value <= 1}
        onClick={() => set({ [name]: value - 1 })}><Minus size={14} /></button>
      <input inputMode="numeric" aria-label="How many" maxLength={2} disabled={locked}
        value={typing ?? value} onChange={(e) => setTyping(e.target.value.replace(/\D/g, ''))}
        onBlur={finish} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
      <button aria-label="One more" disabled={locked || value >= 99}
        onClick={() => set({ [name]: value + 1 })}><Plus size={14} /></button>
    </div>
  )
}
