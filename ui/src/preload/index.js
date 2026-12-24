import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('engine', {
  tell: (command) => ipcRenderer.send('command', command),
  listen: (hear) => {
    const listener = (_, news) => hear(news)
    ipcRenderer.on('news', listener)
    return () => ipcRenderer.removeListener('news', listener)
  }
})
