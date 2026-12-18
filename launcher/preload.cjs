const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('launcher', {
  getState: () => ipcRenderer.invoke('get-state'),
  onState: callback => ipcRenderer.on('state', (_event, state) => callback(state)),
  minimize: () => ipcRenderer.invoke('minimize'),
  maximize: () => ipcRenderer.invoke('maximize'),
  close: () => ipcRenderer.invoke('close'),
  play: () => ipcRenderer.invoke('play'),
  chooseDirectory: () => ipcRenderer.invoke('choose-directory'),
  signIn: () => ipcRenderer.invoke('sign-in'),
  cancelSignIn: () => ipcRenderer.invoke('cancel-sign-in'),
  signOut: () => ipcRenderer.invoke('sign-out'),
});
