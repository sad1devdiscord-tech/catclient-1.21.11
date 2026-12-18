import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import webbrowser

from install import GAME, LOADER, atomic_write, game_directory, install, open_minecraft

HERE = Path(__file__).resolve().parent
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else HERE
CONFIG_FILE = APP_DIR / 'launcher-config.json'
BG = '#09111f'
PANEL = '#101d31'
HERO = '#0b1428'
FIELD = '#152643'
BLUE = '#2864eb'
HOVER = '#387aff'
TEXT = '#f1f6ff'
MUTED = '#9aaccc'
BORDER = '#203554'
FONT = {'win32': 'Segoe UI', 'darwin': 'Helvetica Neue'}.get(sys.platform, 'DejaVu Sans')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def service_url():
    value = os.environ.get('CATVISUALS_URL')
    if not value and CONFIG_FILE.is_file():
        value = json.loads(CONFIG_FILE.read_text(encoding='utf-8'))['server_url']
    value = (value or 'http://127.0.0.1:5000').rstrip('/')
    parsed = urlsplit(value)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.path
            or parsed.query or parsed.fragment
            or (parsed.scheme != 'https' and not (
                parsed.scheme == 'http' and parsed.hostname in {'localhost', '127.0.0.1', '::1'}
            ))):
        raise ValueError('Укажите HTTPS-адрес сервера CatVisuals в launcher-config.json.')
    return value


def session_path():
    directory = Path(os.environ.get(
        'LOCALAPPDATA' if sys.platform == 'win32' else 'XDG_CONFIG_HOME',
        Path.home() / ('Library/Application Support' if sys.platform == 'darwin' else '.config'),
    ))
    return directory / 'CatVisuals' / 'session.json'


class ServiceError(Exception):
    pass


class InvalidSession(ServiceError):
    pass


class AccountService:
    def __init__(self, base):
        self.base = base
        self.opener = build_opener(NoRedirect())

    def request(self, route, payload=None, token=None):
        headers = {'Accept': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        data = None
        if payload is not None:
            data = json.dumps(payload).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        try:
            with self.opener.open(Request(self.base + route, data, headers), timeout=12) as result:
                return json.load(result)
        except HTTPError as error:
            if error.code == 401:
                msg = 'Неверный логин или пароль.' if route == '/api/login' else 'Войдите снова.'
                raise InvalidSession(msg) from error
            if error.code == 429:
                raise ServiceError('Слишком много попыток. Попробуйте через минуту.') from error
            if error.code == 404 and route.startswith('/api/browser/'):
                raise ServiceError('Время входа через сайт истекло. Начните заново.') from error
            raise ServiceError(f'Ошибка сервера CatVisuals ({error.code}).') from error
        except (URLError, TimeoutError, OSError, ValueError) as error:
            raise ServiceError('Не удалось связаться с сервером CatVisuals.') from error


def label(parent, text='', *, background=PANEL, color=TEXT, size=11, bold=False, **kwargs):
    return tk.Label(parent, text=text, bg=background, fg=color,
                    font=(FONT, size, 'bold' if bold else 'normal'), **kwargs)


def button(parent, text, action, *, primary=False, text_only=False, background=PANEL):
    base = BLUE if primary else background if text_only else FIELD
    return tk.Button(parent, text=text, command=action, bg=base, fg=TEXT,
                     activebackground=HOVER if primary else BORDER, activeforeground=TEXT,
                     disabledforeground=MUTED, relief='flat', borderwidth=0,
                     cursor='hand2', font=(FONT, 11, 'bold'), padx=16, pady=9,
                     highlightthickness=1, highlightbackground=base, highlightcolor='#8cb5ff')


class Launcher:
    def __init__(self, root, service):
        self.root, self.service = root, service
        self.events = SimpleQueue()
        self.status = tk.StringVar()
        self.game_dir = tk.StringVar(value=str(game_directory()))
        self.token = None
        self.login = None
        self.controls = []
        self.backdrop = None
        root.title('CatVisuals Launcher')
        root.configure(bg=BG)
        root.geometry('1100x680')
        root.minsize(890, 560)
        root.after(40, self.process_events)
        self.show_login()
        self.restore()

    def process_events(self):
        try:
            while True:
                callback, value = self.events.get_nowait()
                callback(value)
        except Empty:
            pass
        self.root.after(40, self.process_events)

    def set_busy(self, busy):
        for control in self.controls:
            control.configure(state='disabled' if busy else 'normal')
        self.busy = busy

    def work(self, task, success, failure=None):
        if self.busy:
            return
        self.set_busy(True)

        def finish(callback, value):
            self.set_busy(False)
            callback(value)

        def worker():
            try:
                value = task()
            except (ServiceError, OSError, ValueError) as error:
                self.events.put((lambda item: finish(failure or self.show_error, item), error))
            else:
                self.events.put((lambda item: finish(success, item), value))

        threading.Thread(target=worker, daemon=True).start()

    def show_error(self, message):
        self.status.set(str(message))

    def reset_screen(self):
        self.controls = []
        self.busy = False
        for child in self.root.winfo_children():
            child.destroy()
        self.status.set('')
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill='x', padx=26, pady=(18, 14))
        label(header, 'CatVisuals', background=BG, size=20, bold=True).pack(side='left')
        label(header, 'JAVA EDITION', background=BG, color=MUTED, size=9, bold=True).pack(
            side='left', padx=14,
        )
        return header

    def show_login(self):
        self.reset_screen()
        card = tk.Frame(self.root, bg=PANEL, padx=34, pady=26,
                        highlightthickness=1, highlightbackground=BORDER)
        card.pack(expand=True)
        label(card, 'Вход в CatVisuals', size=23, bold=True).pack(anchor='w', pady=(0, 20))
        entries = []
        for field in ('Логин', 'Пароль'):
            label(card, field, color=MUTED).pack(anchor='w', pady=(0, 5))
            entry = tk.Entry(card, bg=FIELD, fg=TEXT, insertbackground=TEXT, width=34,
                             font=(FONT, 13), relief='flat', highlightthickness=1,
                             highlightbackground=BORDER, highlightcolor='#8cb5ff',
                             show='●' if field == 'Пароль' else '')
            entry.pack(fill='x', ipady=9, pady=(0, 13))
            entries.append(entry)

        def submit():
            if self.busy:
                return
            username, password = (entry.get() for entry in entries)
            if not username.strip() or not password:
                self.show_error('Введите логин и пароль.')
                return
            entries[1].delete(0, 'end')
            self.status.set('Вход…')
            self.work(lambda: self.service.request('/api/login', {
                'login': username.strip(), 'password': password,
            }), self.signed_in)

        for entry in entries:
            entry.bind('<Return>', lambda _: submit())
        submit_button = button(card, 'Войти', submit, primary=True)
        submit_button.pack(fill='x', pady=(1, 4))
        forgot = button(card, 'Забыли пароль?', lambda: self.open_site('/forgot'), text_only=True)
        forgot.pack(fill='x')
        website = button(card, 'Войти через сайт', self.browser_login, text_only=True)
        website.pack(fill='x')
        self.controls = [*entries, submit_button, forgot, website]
        label(card, color='#a8c1ff', textvariable=self.status, wraplength=290,
              justify='left').pack(anchor='w', pady=(7, 0))
        entries[0].focus_set()

    def open_site(self, route):
        if not webbrowser.open(self.service.base + route):
            self.show_error('Не удалось открыть браузер.')
            return False
        return True

    def browser_login(self):
        self.status.set('Подготовка входа через сайт…')

        def poll(pair):
            if not self.open_site('/browser/' + pair['id']):
                return
            self.status.set('Завершите вход в браузере.')

            def wait_for_login():
                deadline = time.monotonic() + 300
                while time.monotonic() < deadline:
                    result = self.service.request('/api/browser/' + pair['id'], {}, pair['secret'])
                    if not result.get('pending'):
                        return result
                    time.sleep(2)
                raise ServiceError('Время входа через сайт истекло. Начните заново.')

            self.work(wait_for_login, self.signed_in)

        self.work(lambda: self.service.request('/api/browser', {}), poll)

    def restore(self):
        try:
            saved = json.loads(session_path().read_text(encoding='utf-8'))
            token = saved['token']
            if saved['server'] != self.service.base or not isinstance(token, str):
                return
        except (OSError, ValueError, KeyError, TypeError):
            return
        self.status.set('Проверка сессии…')
        self.work(lambda: self.service.request('/api/session', token=token),
                  lambda result: self.signed_in({**result, 'token': token}))

    def signed_in(self, result):
        self.token, self.login = result['token'], result['login']
        try:
            atomic_write(session_path(), json.dumps({
                'server': self.service.base, 'token': self.token,
            }).encode('utf-8'))
        except OSError:
            self.show_home()
            self.status.set('Вход выполнен. Сессию не удалось сохранить на этом устройстве.')
        else:
            self.show_home()

    def sign_out(self):
        def finished(_):
            self.token = self.login = None
            try:
                session_path().unlink(missing_ok=True)
            except OSError:
                self.show_login()
                self.status.set('Сессия на сервере завершена. Локальный файл не удалось удалить.')
                return
            self.show_login()

        self.work(lambda: self.service.request('/api/logout', {}, self.token), finished)

    def show_home(self):
        header = self.reset_screen()
        label(header, self.login, background=BG, color=MUTED, bold=True).pack(side='right')

        workspace = tk.Frame(self.root, bg=BG)
        workspace.pack(fill='both', expand=True, padx=26, pady=(0, 22))
        workspace.columnconfigure(0, weight=1)
        workspace.rowconfigure(0, weight=1)
        main = tk.Frame(workspace, bg=BG)
        main.grid(row=0, column=0, sticky='nsew', padx=(0, 14))
        side = tk.Frame(workspace, bg=PANEL, width=238, padx=18, pady=19,
                        highlightthickness=1, highlightbackground=BORDER)
        side.grid(row=0, column=1, sticky='nsew')
        side.pack_propagate(False)

        hero = tk.Canvas(main, bg=HERO, highlightthickness=1, highlightbackground=BORDER)
        hero.pack(fill='both', expand=True, pady=(0, 13))
        try:
            from PIL import Image, ImageOps, ImageTk
            with Image.open(HERE / 'hero.webp') as artwork:
                original = artwork.copy()

            def draw(event):
                self.backdrop = ImageTk.PhotoImage(
                    ImageOps.fit(original, (event.width, event.height), centering=(0.62, 0.53))
                )
                hero.itemconfigure(image_item, image=self.backdrop)

            image_item = hero.create_image(0, 0, anchor='nw')
            hero.bind('<Configure>', draw)
        except (ImportError, OSError):
            pass

        block = tk.Frame(hero, bg=HERO, padx=20, pady=18)
        hero.create_window(30, 52, window=block, anchor='nw')
        label(block, f'MINECRAFT {GAME}', background=HERO, color='#83b4ff', size=10,
              bold=True).pack(anchor='w')
        label(block, 'CatVisuals', background=HERO, size=31, bold=True).pack(anchor='w', pady=(4, 15))
        play = button(block, f'Запустить {GAME}', self.play, primary=True)
        play.pack(anchor='w')

        settings = tk.Frame(main, bg=PANEL, padx=16, pady=14,
                            highlightthickness=1, highlightbackground=BORDER)
        settings.pack(fill='x')
        label(settings, 'Папка Minecraft', size=12, bold=True).pack(anchor='w')
        row = tk.Frame(settings, bg=PANEL)
        row.pack(fill='x', pady=(6, 0))
        path_label = label(row, color=MUTED, textvariable=self.game_dir, anchor='w', wraplength=375,
                           justify='left')
        path_label.pack(side='left', fill='x', expand=True)
        browse = button(row, 'Выбрать', self.choose_directory)
        browse.pack(side='right')
        label(settings, color='#a8c1ff', textvariable=self.status, wraplength=470,
              justify='left').pack(anchor='w', pady=(5, 0))

        label(side, 'Профиль', size=15, bold=True).pack(anchor='w')
        label(side, self.login, color='#83b4ff', size=13, bold=True,
              wraplength=190, justify='left').pack(anchor='w', pady=(14, 3))
        label(side, 'Аккаунт CatVisuals', color=MUTED).pack(anchor='w')
        tk.Frame(side, bg=BORDER, height=1).pack(fill='x', pady=21)
        label(side, 'Установка', size=13, bold=True).pack(anchor='w')
        label(side, f'Minecraft Java {GAME}\nFabric Loader {LOADER}', color=MUTED,
              justify='left').pack(anchor='w', pady=(8, 0))
        logout = button(side, 'Выйти из аккаунта', self.sign_out)
        logout.pack(side='bottom', fill='x')
        self.controls = [play, browse, logout]

    def choose_directory(self):
        selected = filedialog.askdirectory(initialdir=self.game_dir.get(), parent=self.root)
        if selected:
            self.game_dir.set(selected)

    def play(self):
        if not messagebox.askokcancel('Запуск CatVisuals',
                                      'Закройте Minecraft Launcher, если он открыт, затем нажмите OK.',
                                      parent=self.root):
            return
        path = Path(self.game_dir.get())
        token = self.token

        def start():
            self.service.request('/api/session', token=token)
            install(path, lambda message: self.events.put((self.status.set, message)))
            open_minecraft()

        self.status.set('Проверка сессии…')
        def failed(error):
            if isinstance(error, InvalidSession):
                self.token = self.login = None
                self.show_login()
            self.show_error(error)

        self.work(start, lambda _: self.status.set(
            f'В Minecraft Launcher выберите CatVisuals {GAME} и нажмите «Играть».',
        ), failed)


def main():
    root = tk.Tk()
    try:
        Launcher(root, AccountService(service_url()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        root.withdraw()
        messagebox.showerror('CatVisuals', str(error), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == '__main__':
    main()
