'use strict';

const $ = id => document.getElementById(id);
const app = window.launcher;

function view(section) {
  const home = section === 'home';
  $('home').hidden = !home;
  $('settings').hidden = home;
  for (const [tab, selected] of [[$('home-tab'), home], [$('settings-tab'), !home]]) {
    tab.classList.toggle('selected', selected);
    if (selected) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
}

function render(state) {
  const waiting = state.phase === 'connecting' || state.phase === 'browser';
  const busy = state.phase !== 'idle';
  $('title-account').textContent = state.login || 'Гость';
  $('hero-game').textContent = state.game;
  $('play-text').textContent = state.phase === 'installing' ? 'Установка…' : `Запустить ${state.game}`;
  $('play').disabled = busy;
  $('directory').textContent = state.directory;
  $('settings-version').textContent = `Minecraft ${state.game} · Fabric Loader ${state.fabric}`;
  $('choose-directory').disabled = state.phase === 'installing';

  $('connection-text').textContent = state.connected ? 'Вход через сайт' : 'Сайт не подключён';
  $('online-dot').classList.toggle('online', state.connected);
  $('account-title').textContent = state.login || (waiting ? 'Подтвердите вход' : 'Вход в CatVisuals');
  if (state.login) $('account-description').textContent = 'Аккаунт CatVisuals';
  else if (waiting) $('account-description').textContent = 'Завершите вход в браузере.';
  else if (state.connected) $('account-description').textContent = 'Войдите на сайте, чтобы запустить клиент.';
  else $('account-description').textContent = 'Вход станет доступен после подключения сайта.';
  $('sign-in').hidden = Boolean(state.login) || waiting;
  $('sign-in').disabled = busy || !state.connected;
  $('cancel').hidden = !waiting;
  $('sign-out').hidden = !state.login;
  $('sign-out').disabled = busy;

  $('status').hidden = !state.status;
  $('status').textContent = state.status;
}

$('home-tab').onclick = () => view('home');
$('settings-tab').onclick = () => view('settings');
$('profile-settings').onclick = () => view('settings');

for (const [element, method] of Object.entries({
  minimize: 'minimize', maximize: 'maximize', close: 'close', play: 'play',
  'choose-directory': 'chooseDirectory', 'sign-in': 'signIn',
  cancel: 'cancelSignIn', 'sign-out': 'signOut',
})) {
  $(element).onclick = async () => {
    try {
      await app[method]();
    } catch {
      $('status').hidden = false;
      $('status').textContent = 'Не удалось выполнить действие.';
    }
  };
}

app.onState(render);
app.getState().then(render);
