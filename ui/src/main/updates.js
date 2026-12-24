// New versions, from the latest published release on GitHub. They download by themselves, and
// install when the app closes or when the player asks for it, never in the middle of a game unasked.
import { app } from 'electron'
import updater from 'electron-updater'

const EVERY = 4 * 60 * 60 * 1000

/** Built here (see build.ps1) or run from source, so not a release: it keeps its files apart from
 *  the released app's, and never updates, which would undo the changes being tried. */
export const dev = !app.isPackaged || app.getName() === 'Astrella Dev'

/** What the window shows: this version, the new one while there is one, and how the last look for
 *  one went: 'checking', 'latest', 'failed', or 'never' for a build that does not update. */
export const versions = {
  type: 'versions',
  current: !dev ? app.getVersion() : app.isPackaged ? `dev_${app.getVersion()}` : 'dev',
  next: null, ready: false, check: 'never', checked: null
}

/** Looks for a new version now. Does nothing in a build that does not update. */
export let check = () => {}

/** Calls `changed` when `versions` has, and `failed` if the installer could not be started. */
export function watchForUpdates(changed, failed) {
  if (dev) return
  versions.check = 'checking'
  const { autoUpdater } = updater
  const say = (news) => { Object.assign(versions, news); changed() }
  autoUpdater.on('checking-for-update', () => say({ check: 'checking' }))
  autoUpdater.on('update-not-available', () => say({ next: null, check: 'latest', checked: Date.now() }))
  autoUpdater.on('update-available', ({ version }) => say({ next: version, ready: false }))
  autoUpdater.on('update-downloaded', ({ version }) => {
    clearInterval(timer)
    say({ next: version, ready: true })
  })
  autoUpdater.on('error', (e) => {                   // offline, mostly: the next check may work
    console.error('Update:', e.message)
    if (versions.ready) failed()
    else say({ next: null, check: 'failed' })
  })
  check = () => {
    if (!versions.ready) autoUpdater.checkForUpdates().catch(() => {})    // 'error' has it too
  }
  const timer = setInterval(check, EVERY)
  check()
}

/** Quits, installs and opens the new version. The engine must have ended. */
export const install = () => updater.autoUpdater.quitAndInstall()
