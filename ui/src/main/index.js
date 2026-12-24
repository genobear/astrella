// The window. Everything about the phone happens in src/engine.py, which this starts and which
// ends by itself when its stdin closes, however this app ends.
import { app, BrowserWindow, ipcMain, Menu } from 'electron'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { check, dev, install, versions, watchForUpdates } from './updates.js'

const NAME = dev ? 'Astrella Dev' : 'Astrella'
const HOME = join(process.env.APPDATA || app.getPath('appData'), NAME)
app.setPath('userData', join(HOME, 'window'))        // Electron's own files, apart from ours

let win, engine, quitting = false, updating = false

function engineCommand() {
  if (app.isPackaged) return [join(process.resourcesPath, 'engine', 'engine.exe'), []]
  const project = join(app.getAppPath(), '..')
  const python = join(project, '.venv', 'Scripts', 'python.exe')
  return [existsSync(python) ? python : 'python', [join(project, 'src', 'engine.py')]]
}

function startEngine() {
  const [file, args] = engineCommand()
  const child = engine = spawn(file, args, {
    windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, ASTRELLA_HOME: HOME }
  })
  let errors = '', ended = false
  child.stderr.on('data', (data) => { errors = (errors + data).slice(-2000) })
  child.stdin.on('error', () => {})                  // it has gone; 'exit' deals with that
  createInterface({ input: child.stdout }).on('line', (line) => {
    const news = JSON.parse(line)
    if (news.type === 'state') win?.setAlwaysOnTop(news.options.on_top)
    show(news)
  })
  const end = (problem) => {
    if (ended) return
    ended = true
    if (engine === child) engine = null
    if (quitting) return leave()
    console.error('Engine ended:', problem, errors)
    show({ type: 'crashed', problem: errors.trim().split('\n').pop() || String(problem) })
  }
  child.on('error', (e) => end(e.message))
  child.on('exit', (code) => end(`It ended with code ${code}`))
}

function show(news) {
  if (win && !win.isDestroyed()) win.webContents.send('news', news)
}

/** Once the engine has ended, so that its files can be replaced. */
function leave() {
  if (updating) install()
  else app.quit()
}

function update() {
  if (!versions.ready || updating) return
  updating = true
  if (engine) app.quit()                             // ends it first, then comes to leave()
  else leave()
}

function updateFailed() {
  if (!updating) return
  quitting = updating = false
  tell({ do: 'hello' })                              // carry on as before
}

function tell(command) {
  if (command.do === 'update') return update()
  if (command.do === 'check') return check()
  if (command.do === 'hello') {
    show(versions)
    if (!engine) startEngine()
  }
  engine?.stdin.write(JSON.stringify(command) + '\n')
}

function openWindow() {
  win = new BrowserWindow({
    title: NAME,
    width: 600,
    height: 820,
    minWidth: 440,
    minHeight: 580,
    show: false,
    backgroundColor: '#0e0f22',
    icon: app.isPackaged ? undefined : join(app.getAppPath(), '..', 'src', 'astrella-dev.ico'),
    titleBarStyle: 'hidden',
    titleBarOverlay: { color: '#0e0f22', symbolColor: '#a6abd8', height: 40 },
    webPreferences: { preload: join(__dirname, '../preload/index.js'), sandbox: true }
  })
  win.on('page-title-updated', (event) => event.preventDefault())      // keep NAME
  win.once('ready-to-show', () => win.show())
  win.on('closed', () => { win = null })
  // never play on behind a window whose Stop button does not work
  win.on('unresponsive', () => tell({ do: 'stop' }))
  win.webContents.on('render-process-gone', () => {
    tell({ do: 'stop' })
    if (!quitting) win?.reload()
  })
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event) => event.preventDefault())
  if (process.env.ELECTRON_RENDERER_URL) win.loadURL(process.env.ELECTRON_RENDERER_URL)
  else win.loadFile(join(__dirname, '../renderer/index.html'))
}

if (!app.requestSingleInstanceLock()) {              // two would both tap the phone
  app.quit()
} else {
  app.on('second-instance', () => {
    if (win?.isMinimized()) win.restore()
    win?.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('before-quit', (event) => {
    quitting = true
    if (!engine) return
    event.preventDefault()                           // end() quits again once it has ended
    const child = engine
    child.stdin.end()
    setTimeout(() => child.kill(), 3000).unref()
  })
  app.whenReady().then(() => {
    if (app.isPackaged) Menu.setApplicationMenu(null)
    ipcMain.on('command', (_, command) => tell(command))
    openWindow()
    watchForUpdates(() => show(versions), updateFailed)
  })
}
