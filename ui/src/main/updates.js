// New versions, from the latest published release on GitHub. They download by themselves, and
// install when the app closes or when the window asks for it, never in the middle of a game.
import { app } from 'electron'
import updater from 'electron-updater'

const EVERY = 4 * 60 * 60 * 1000

/** What the window shows: this version, and the new one while there is one. */
export const versions = { type: 'versions', current: app.getVersion(), next: null, ready: false }

/** Calls `changed` when `versions` has, and `failed` if the installer could not be started. */
export function watchForUpdates(changed, failed) {
  // 0.0.0 was built from source: a release would undo the changes being tried
  if (!app.isPackaged || versions.current === '0.0.0') return
  const { autoUpdater } = updater
  const found = (next, ready) => { Object.assign(versions, { next, ready }); changed() }
  autoUpdater.on('update-available', ({ version }) => found(version, false))
  autoUpdater.on('update-downloaded', ({ version }) => { clearInterval(timer); found(version, true) })
  autoUpdater.on('error', (e) => {                   // offline, mostly: the next check may work
    console.error('Update:', e.message)
    if (versions.ready) failed()
    else if (versions.next) found(null, false)
  })
  const check = () => autoUpdater.checkForUpdates().catch(() => {})    // 'error' has it too
  const timer = setInterval(check, EVERY)
  check()
}

/** Quits, installs and opens the new version. The engine must have ended. */
export const install = () => updater.autoUpdater.quitAndInstall()
