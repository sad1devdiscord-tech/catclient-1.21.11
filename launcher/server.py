import hashlib
import os
from pathlib import Path
import secrets
import smtplib
import sqlite3
import ssl
import time
from contextlib import contextmanager
from email.message import EmailMessage
from urllib.parse import urlsplit

import click
from flask import Flask, abort, jsonify, render_template_string, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect, generate_csrf
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ['CATVISUALS_SECRET']
BASE_URL = os.environ.get('CATVISUALS_URL', 'http://127.0.0.1:5000').rstrip('/')
parsed_url = urlsplit(BASE_URL)
if parsed_url.scheme != 'https' and not (
    parsed_url.scheme == 'http' and parsed_url.hostname in {'localhost', '127.0.0.1', '::1'}
):
    raise RuntimeError('CATVISUALS_URL должен использовать HTTPS вне локального компьютера.')
app.config.update(
    SESSION_COOKIE_SECURE=parsed_url.scheme == 'https',
    SESSION_COOKIE_SAMESITE='Lax',
    MAX_CONTENT_LENGTH=16_384,
)
csrf = CSRFProtect(app)
limiter = Limiter(get_remote_address, app=app, storage_uri='memory://')
reset_signer = URLSafeTimedSerializer(app.secret_key, salt='catvisuals-reset')
DB = Path(os.environ.get('CATVISUALS_DB', 'catvisuals.sqlite3'))
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))
SESSION_LIFETIME = 30 * 86400
PAIRING_LIFETIME = 300

FORM = '''<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} · CatVisuals</title>
<style>
body{background:#12111c;color:#faf8ff;font:16px system-ui;margin:0;display:grid;min-height:100vh;place-items:center}
main{background:#201e30;padding:32px;border-radius:18px;width:min(350px,calc(100vw - 96px))}
label{display:block;margin:14px 0}input{box-sizing:border-box;width:100%;display:block;margin-top:6px;padding:10px}
button{padding:10px 20px;background:#a994ff;border:0;border-radius:8px;font:inherit;font-weight:bold}
</style>
<main><h1>{{ title }}</h1>{% if message %}<p>{{ message }}</p>{% endif %}
{% if fields %}<form method="post">
<input type="hidden" name="csrf_token" value="{{ csrf }}">
{% for name, label, type, autocomplete in fields %}
<label>{{ label }}<input name="{{ name }}" type="{{ type }}" autocomplete="{{ autocomplete }}" maxlength="254" required></label>
{% endfor %}
<button>{{ button }}</button></form>{% endif %}</main></html>'''
CREDENTIALS = (
    ('login', 'Логин', 'text', 'username'),
    ('password', 'Пароль', 'password', 'current-password'),
)
NEW_PASSWORD = (('password', 'Новый пароль', 'password', 'new-password'),)
EMAIL = (('email', 'Почта', 'email', 'email'),)


@contextmanager
def database():
    connection = sqlite3.connect(DB)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


with database() as db:
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            login TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY, login TEXT NOT NULL, expires INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS browser_logins (
            id TEXT PRIMARY KEY, secret TEXT NOT NULL, login TEXT, expires INTEGER NOT NULL
        );
    """)


@app.after_request
def protect_responses(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    return response


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def authenticate(db, login, password):
    login = login.strip().lower()
    row = db.execute('SELECT password FROM users WHERE login = ?', (login,)).fetchone()
    valid = check_password_hash(row[0] if row else DUMMY_HASH, password)
    return login if row and valid else None


def create_session(db, login):
    db.execute('DELETE FROM sessions WHERE expires <= ?', (int(time.time()),))
    token = secrets.token_urlsafe(32)
    db.execute('INSERT INTO sessions VALUES (?, ?, ?)',
               (fingerprint(token), login, int(time.time()) + SESSION_LIFETIME))
    return jsonify(token=token, login=login)


def form(title, fields=(), button='', message=''):
    return render_template_string(FORM, title=title, fields=fields, button=button,
                                  message=message, csrf=generate_csrf())


@app.post('/api/login')
@csrf.exempt
@limiter.limit('10/minute')
def login_api():
    data = request.get_json()
    if not isinstance(data, dict) or not all(
        isinstance(data.get(field), str) and len(data[field]) <= 254
        for field in ('login', 'password')
    ):
        abort(400)
    with database() as db:
        login = authenticate(db, data['login'], data['password'])
        if login is None:
            return jsonify(error='Неверный логин или пароль.'), 401
        return create_session(db, login)


@app.get('/api/session')
def session_api():
    token = request.headers.get('Authorization', '').removeprefix('Bearer ')
    with database() as db:
        row = db.execute('SELECT login FROM sessions WHERE token = ? AND expires > ?',
                         (fingerprint(token), int(time.time()))).fetchone()
    return jsonify(login=row[0]) if row else (jsonify(error='Войдите снова.'), 401)


@app.post('/api/logout')
@csrf.exempt
def logout_api():
    token = request.headers.get('Authorization', '').removeprefix('Bearer ')
    with database() as db:
        db.execute('DELETE FROM sessions WHERE token = ?', (fingerprint(token),))
    return jsonify(ok=True)


@app.post('/api/browser')
@csrf.exempt
@limiter.limit('12/minute')
def start_browser():
    public_id, secret = secrets.token_urlsafe(24), secrets.token_urlsafe(32)
    now = int(time.time())
    with database() as db:
        db.execute('DELETE FROM browser_logins WHERE expires <= ?', (now,))
        db.execute('INSERT INTO browser_logins VALUES (?, ?, NULL, ?)',
                   (public_id, fingerprint(secret), now + PAIRING_LIFETIME))
    return jsonify(id=public_id, secret=secret)


@app.post('/api/browser/<public_id>')
@csrf.exempt
@limiter.limit('70/minute')
def finish_browser(public_id):
    secret = request.headers.get('Authorization', '').removeprefix('Bearer ')
    credentials = (public_id, fingerprint(secret), int(time.time()))
    with database() as db:
        row = db.execute(
            'SELECT login FROM browser_logins WHERE id = ? AND secret = ? AND expires > ?', credentials
        ).fetchone()
        if not row:
            abort(404)
        if row[0] is None:
            return jsonify(pending=True)
        deleted = db.execute(
            'DELETE FROM browser_logins WHERE id = ? AND secret = ? AND expires > ?', credentials
        )
        if deleted.rowcount != 1:
            abort(404)
        return create_session(db, row[0])


@app.route('/browser/<public_id>', methods=['GET', 'POST'])
@limiter.limit('20/minute')
def browser(public_id):
    now = int(time.time())
    with database() as db:
        exists = db.execute(
            'SELECT 1 FROM browser_logins WHERE id = ? AND expires > ? AND login IS NULL',
            (public_id, now),
        ).fetchone()
        if not exists:
            return form('Срок входа истёк', message='Откройте страницу входа заново из лаунчера.'), 404
        if request.method == 'POST':
            login = authenticate(db, request.form.get('login', ''), request.form.get('password', ''))
            if login is None:
                return form('Вход в CatVisuals', CREDENTIALS, 'Войти', 'Неверный логин или пароль.'), 401
            updated = db.execute(
                'UPDATE browser_logins SET login = ? WHERE id = ? AND expires > ? AND login IS NULL',
                (login, public_id, now),
            )
            if updated.rowcount == 1:
                return form('Вход выполнен', message='Вернитесь в лаунчер CatVisuals.')
            abort(409)
    return form('Вход в CatVisuals', CREDENTIALS, 'Войти')


def send_reset(email, token):
    message = EmailMessage()
    message['From'] = os.environ['CATVISUALS_SMTP_FROM']
    message['To'] = email
    message['Subject'] = 'Сброс пароля CatVisuals'
    link = f'{BASE_URL}/reset/{token}'
    message.set_content(f'Ссылка действует 30 минут.\n\n{link}\n')
    with smtplib.SMTP(os.environ['CATVISUALS_SMTP_HOST'],
                      int(os.environ.get('CATVISUALS_SMTP_PORT', '587')), timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if user := os.environ.get('CATVISUALS_SMTP_USER'):
            smtp.login(user, os.environ['CATVISUALS_SMTP_PASSWORD'])
        smtp.send_message(message)


@app.route('/forgot', methods=['GET', 'POST'])
@limiter.limit('8/minute')
def forgot():
    if request.method == 'GET':
        return form('Восстановление пароля', EMAIL, 'Отправить ссылку')
    if not os.environ.get('CATVISUALS_SMTP_HOST'):
        return form('Восстановление пароля', message='Почта пока не настроена. Обратитесь к администратору.'), 503
    email = request.form.get('email', '').strip().lower()
    with database() as db:
        account = db.execute('SELECT login, password FROM users WHERE email = ?', (email,)).fetchone()
    if account:
        try:
            send_reset(email, reset_signer.dumps([account[0], fingerprint(account[1])]))
        except (OSError, KeyError, ValueError):
            app.logger.exception('Не удалось отправить письмо восстановления')
    return form('Проверьте почту', message='Если аккаунт с такой почтой есть, на неё отправлена ссылка.')


@app.route('/reset/<token>', methods=['GET', 'POST'])
@limiter.limit('10/minute')
def reset(token):
    try:
        login, expected = reset_signer.loads(token, max_age=1800)
    except BadSignature:
        return form('Ссылка недействительна', message='Запросите новую ссылку для сброса пароля.'), 400
    with database() as db:
        row = db.execute('SELECT password FROM users WHERE login = ?', (login,)).fetchone()
        if not row or fingerprint(row[0]) != expected:
            return form('Ссылка недействительна', message='Запросите новую ссылку для сброса пароля.'), 400
        if request.method == 'POST':
            password = request.form.get('password', '')
            if not 12 <= len(password) <= 254:
                return form('Новый пароль', NEW_PASSWORD, 'Сохранить', 'Используйте от 12 до 254 символов.'), 400
            updated = db.execute('UPDATE users SET password = ? WHERE login = ? AND password = ?',
                                 (generate_password_hash(password), login, row[0]))
            if updated.rowcount != 1:
                abort(409)
            db.execute('DELETE FROM sessions WHERE login = ?', (login,))
            db.execute('DELETE FROM browser_logins WHERE login = ?', (login,))
            return form('Пароль обновлён', message='Войдите в лаунчер с новым паролем.')
    return form('Новый пароль', NEW_PASSWORD, 'Сохранить')


@app.cli.command('add-user')
@click.argument('login')
@click.argument('email')
@click.password_option()
def add_user(login, email, password):
    login, email = login.strip().lower(), email.strip().lower()
    if not 1 <= len(login) <= 64 or '@' not in email or not 12 <= len(password) <= 254:
        raise click.ClickException('Укажите логин, почту и пароль длиной 12–254 символа.')
    try:
        with database() as db:
            db.execute('INSERT INTO users VALUES (?, ?, ?)', (login, email, generate_password_hash(password)))
    except sqlite3.IntegrityError as error:
        raise click.ClickException('Логин или почта уже используются.') from error
    click.echo(f'Аккаунт {login} создан.')
