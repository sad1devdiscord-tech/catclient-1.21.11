const { app, BrowserWindow, dialog, ipcMain, net, safeStorage, shell } = require('electron');
const { spawn } = require('node:child_process');
const fs = require('node:fs/promises');
const path = require('node:path');
const { Accounts, readOrigin } = require('./auth.cjs');
const { GAME, FABRIC, defaultGameDirectory, install, atomicWrite } = require('./install.cjs');

let window;
let accounts;
let pairing;
let installing = false;
let settingsFile;
const state = {
  game: GAME, fabric: FABRIC, directory: '', login: null, connected: false,
  status: '', phase: 'idle',
};

function update(changes) {
  Object.assign(state, changes);
  if (window && !window.isDestroyed()) window.webContents.send('state', { ...state });
}

function handler(channel, fn) {
  ipcMain.handle(channel, async event => {
    if (!window || event.sender !== window.webContents || event.senderFrame !== window.webContents.mainFrame) {
      throw new Error('Недопустимый источник команды.');
    }
    try {
      return await fn();
    } catch (error) {
      update({ status: error.message || 'Не удалось выполнить действие.' });
      return null;
    }
  });
}

function spawnApp(binary, args = []) {
  return new Promise((resolve, reject) => {
    const child = spawn(binary, args, { detached: true, stdio: 'ignore', windowsHide: true });
    child.once('error', reject);
    child.once('spawn', () => {
      child.unref();
      resolve();
    });
  });
}

async function openMinecraft() {
  if (process.platform === 'win32') {
    for (const dir of [process.env['ProgramFiles(x86)'], process.env.ProgramFiles].filter(Boolean)) {
      const binary = path.join(dir, 'Minecraft Launcher', 'MinecraftLauncher.exe');
      if (await fs.access(binary).then(() => true, () => false)) return spawnApp(binary);
    }
    return spawnApp('explorer.exe', [String.raw`shell:AppsFolder\Microsoft.4297127D64EC6_8wekyb3d8bbwe!Minecraft`]);
  }
  if (process.platform === 'darwin') return spawnApp('open', ['-a', 'Minecraft']);

  try {
    await spawnApp('minecraft-launcher');
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
    if (state.directory.includes('/.var/app/com.mojang.Minecraft/')) {
      await spawnApp('flatpak', ['run', 'com.mojang.Minecraft']);
      return;
    }
    throw new Error('Откройте официальный Minecraft Launcher вручную.');
  }
}

function registerHandlers() {
  handler('get-state', () => ({ ...state }));
  handler('minimize', () => window.minimize());
  handler('maximize', () => window.isMaximized() ? window.unmaximize() : window.maximize());
  handler('close', () => window.close());

  handler('choose-directory', async () => {
    if (installing) return;
    const choice = await dialog.showOpenDialog(window, {
      title: 'Выберите папку Minecraft', defaultPath: state.directory, properties: ['openDirectory'],
    });
    if (choice.canceled) return;
    const directory = choice.filePaths[0];
    await atomicWrite(settingsFile, JSON.stringify({ directory }));
    update({ directory, status: '' });
  });

  handler('sign-in', async () => {
    if (pairing || installing || state.login) return;
    if (!accounts?.origin) {
      update({ status: 'Сайт входа ещё не подключён к этой сборке.' });
      return;
    }

    pairing = new AbortController();
    const { signal } = pairing;
    update({ phase: 'connecting', status: 'Подготовка входа…' });
    try {
      const login = await accounts.signIn(signal, () => {
        update({ phase: 'browser', status: 'Завершите вход в браузере.' });
      });
      update({ login, status: '' });
    } catch (error) {
      if (!signal.aborted) throw error;
      update({ status: 'Вход отменён.' });
    } finally {
      pairing = null;
      update({ phase: 'idle' });
    }
  });

  handler('cancel-sign-in', () => {
    if (state.phase === 'browser' || state.phase === 'connecting') pairing?.abort();
  });

  handler('sign-out', async () => {
    if (state.phase !== 'idle' || !state.login) return;
    update({ phase: 'signing-out' });
    try {
      await accounts.signOut();
      update({ login: null, status: '' });
    } finally {
      update({ phase: 'idle' });
    }
  });

  handler('play', async () => {
    if (installing || state.phase !== 'idle') return;
    if (!state.login) {
      update({ status: accounts?.origin ? 'Войдите через сайт CatVisuals.' : 'Сайт входа ещё не подключён к этой сборке.' });
      return;
    }
    installing = true;
    update({ phase: 'installing', status: 'Проверка сессии…' });
    try {
      const login = await accounts.verify();
      if (!login) {
        update({ login: null, status: 'Сессия истекла. Войдите через сайт снова.' });
        return;
      }
      const result = await dialog.showMessageBox(window, {
        type: 'question', buttons: ['Продолжить', 'Отмена'], defaultId: 0, cancelId: 1,
        message: 'Закройте Minecraft Launcher перед установкой',
        detail: 'CatVisuals добавит профиль Fabric и откроет официальный Minecraft Launcher.',
      });
      if (result.response !== 0) {
        update({ status: '' });
        return;
      }
      await install(state.directory, status => update({ status }), net.fetch);
      update({ status: `Профиль готов. Выберите CatVisuals ${GAME} в Minecraft Launcher.` });
      try {
        await openMinecraft();
      } catch {
        update({ status: `Профиль готов. Откройте Minecraft Launcher и выберите CatVisuals ${GAME}.` });
      }
    } finally {
      installing = false;
      update({ phase: 'idle' });
    }
  });
}

function createWindow() {
  window = new BrowserWindow({
    title: 'CatVisuals Launcher',
    width: 1160, height: 720, minWidth: 850, minHeight: 575,
    frame: false, backgroundColor: '#0a101d', show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      sandbox: true, contextIsolation: true, nodeIntegration: false,
    },
  });
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  window.webContents.on('will-navigate', event => event.preventDefault());
  window.once('ready-to-show', () => window.show());
  window.on('close', event => {
    if (!installing) return;
    event.preventDefault();
    update({ status: 'Дождитесь завершения установки или закройте диалог.' });
  });
  window.on('closed', () => {
    pairing?.abort();
    window = null;
  });
  window.loadFile(path.join(__dirname, 'ui', 'index.html'));
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!window) return;
    if (window.isMinimized()) window.restore();
    window.focus();
  });
  app.whenReady().then(async () => {
    const userData = app.getPath('userData');
    settingsFile = path.join(userData, 'settings.json');
    state.directory = await defaultGameDirectory();
    try {
      const saved = JSON.parse(await fs.readFile(settingsFile, 'utf8'));
      if (typeof saved.directory === 'string' && path.isAbsolute(saved.directory)) state.directory = saved.directory;
    } catch (error) {
      if (error.code !== 'ENOENT') state.status = 'Не удалось прочитать сохранённые настройки.';
    }

    try {
      const config = app.isPackaged ? path.join(path.dirname(process.execPath), 'launcher-config.json')
        : path.join(__dirname, 'launcher-config.json');
      const origin = await readOrigin(config);
      accounts = new Accounts({
        origin, userData, safeStorage, fetchUrl: net.fetch,
        openBrowser: url => shell.openExternal(url),
      });
      state.connected = Boolean(origin);
    } catch (error) {
      state.status = error.message;
    }

    if (accounts?.origin) state.phase = 'restoring';
    registerHandlers();
    createWindow();
    if (accounts?.origin) {
      try {
        update({ login: await accounts.restore() });
      } catch (error) {
        update({ status: error.message });
      } finally {
        update({ phase: 'idle' });
      }
    }
  }).catch(error => {
    dialog.showErrorBox('CatVisuals Launcher', error.message);
    app.quit();
  });

  app.on('window-all-closed', () => app.quit());
}
