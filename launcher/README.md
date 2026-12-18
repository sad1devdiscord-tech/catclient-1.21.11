# CatVisuals Launcher

Лаунчер для отдельного аккаунта CatVisuals и установки клиента на Minecraft Java Edition **1.21.4**. Именно эту версию требует JAR в корне репозитория.

При первом запуске игрок видит поля «Логин» и «Пароль», кнопку «Войти» и ссылки «Забыли пароль?» и «Войти через сайт». После входа открывается главный экран в тёмно-синих тонах. Сессия сохраняется на устройстве до 30 дней. Выход из аккаунта завершает сессию на сервере.

## Локальный запуск

Из папки `launcher`, в первом терминале, с Python 3.11 или новее:

```sh
python -m pip install -r requirements.txt
```

Задайте секрет сервера. Для Bash:

```sh
export CATVISUALS_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
```

Для PowerShell:

```powershell
$env:CATVISUALS_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
```

В том же терминале создайте аккаунт и запустите сервер:

```sh
python -m flask --app server add-user player player@example.com
python -m waitress --listen=127.0.0.1:5000 server:app
```

Команда создания аккаунта запросит пароль. В другом терминале из той же папки запустите клиент:

```sh
python -m pip install -r requirements-desktop.txt
python launcher.py
```

На Linux для графического окна может понадобиться пакет Tk для установленной версии Python. Python для Windows с python.org обычно уже включает Tk.

## Запуск игры

1. Один раз откройте официальный Minecraft Launcher, войдите в Microsoft-аккаунт с Minecraft Java Edition и закройте окно лаунчера.
2. В CatVisuals нажмите «Запустить 1.21.4». Программа установит Fabric Loader 0.19.2, Fabric API и JAR CatVisuals. Моды, миры и настройки профиля хранятся отдельно в папке `.minecraft/catvisuals/1.21.4`.
3. В открывшемся Minecraft Launcher выберите профиль **CatVisuals 1.21.4** и нажмите «Играть». Minecraft Launcher загрузит игровые файлы и Java. Если его окно не открылось автоматически, откройте его вручную.

## Раздача игрокам

- Разместите `server:app` за HTTPS на домене CatVisuals. Задайте серверу `CATVISUALS_URL` с адресом сайта, постоянный случайный `CATVISUALS_SECRET` и `CATVISUALS_DB` с путём к SQLite на постоянном диске. Запускайте один процесс Waitress. При размещении за прокси настройте передачу адреса клиента через доверенный прокси. Лимиты запросов хранятся в памяти процесса.
- Создавайте аккаунты командой `add-user`. Для писем восстановления задайте `CATVISUALS_SMTP_HOST`, `CATVISUALS_SMTP_PORT` (по умолчанию 587, STARTTLS), `CATVISUALS_SMTP_FROM` и, если требуется аутентификация, `CATVISUALS_SMTP_USER` и `CATVISUALS_SMTP_PASSWORD`.
- На Windows запустите `build-windows.bat`. В `dist/launcher-config.json` укажите HTTPS-адрес сервера. Игрокам нужны два файла вместе — `CatVisuals.exe` и `launcher-config.json`. Для запуска этого EXE Python на компьютере игрока не требуется.
