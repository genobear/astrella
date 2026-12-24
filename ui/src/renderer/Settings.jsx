import { TriangleAlert } from 'lucide-react'

const { tell } = window.engine

/** Everything that is not needed while playing. Each group of options is a section of its own. */
export default function Settings({ versions, running }) {
  return (
    <main className="page settings">
      <h2>Settings</h2>
      {versions && <Version {...versions} running={running} />}
    </main>
  )
}

/** This version and getting a newer one. The states are explained in main/updates.js. */
function Version({ current, next, ready, check, checked, running }) {
  const own = check === 'never'                      // built here, so there is nothing to update to
  const checking = check === 'checking'
  const time = checked && new Date(checked).toLocaleTimeString([], { timeStyle: 'short' })
  const news = own ? 'Built from source, so it does not update itself'
    : ready ? `Version ${next} is ready to install`
      : next ? `Downloading version ${next}...`
        : checking ? 'Checking for updates...'
          : check === 'failed' ? 'Could not get updates. Are you online?'
            : `This is the latest version, checked at ${time}`
  return (
    <section className="group" aria-label="Version">
      <div className="row">
        <p>Astrella {!own && current}<small role="status">{news}</small></p>
        {ready
          ? <button className="primary" title="Closes the app, installs it and opens it again"
              onClick={() => tell({ do: 'update' })}>Update now</button>
          : !own && !next && (
            <button className="quiet" disabled={checking} onClick={() => tell({ do: 'check' })}>
              Check for updates
            </button>
          )}
      </div>
      {ready && running && (
        <p className="caution"><TriangleAlert size={16} />Astrella is running. Updating stops it, even
          in the middle of a game, and you have to press Start again afterwards.</p>
      )}
    </section>
  )
}
