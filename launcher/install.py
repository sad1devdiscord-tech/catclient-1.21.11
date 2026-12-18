import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from urllib.request import urlopen

GAME = '1.21.4'
LOADER = '0.19.2'
VERSION = f'fabric-loader-{LOADER}-{GAME}'
PROFILE = f'catvisuals-{GAME}'
MOD = 'catvisuals-1.0.0.jar'
MOD_HASH = '3f11e40d7935b93eb2879b807ba639e0d6ba4a7ce7aa6d511b3f168b29db34f7'
API = 'fabric-api-0.119.4+1.21.4.jar'
API_HASH = '1c7871b6af04edc8b8f0dbad12606d67f6118a11'


def game_directory():
    home = Path.home()
    if sys.platform == 'win32':
        return Path(os.environ.get('APPDATA', home)) / '.minecraft'
    if sys.platform == 'darwin':
        return home / 'Library/Application Support/minecraft'
    normal = home / '.minecraft'
    flatpak = home / '.var/app/com.mojang.Minecraft/.minecraft'
    return flatpak if flatpak.is_dir() and not normal.exists() else normal


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def download(url, limit):
    with urlopen(url, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Сервер прислал файл неожиданного размера.')
    return data


def install_mod(path, digest, algorithm, source, bundled=None):
    def verified(data):
        return hashlib.new(algorithm, data).hexdigest() == digest

    if path.is_file() and verified(path.read_bytes()):
        return
    data = bundled.read_bytes() if bundled and bundled.is_file() else download(source, 16_000_000)
    if not verified(data):
        raise ValueError(f'Контрольная сумма {path.name} не совпадает.')
    atomic_write(path, data)


def install(root, progress):
    root = root.resolve()
    names = ('launcher_profiles.json', 'launcher_profiles_microsoft_store.json')
    profile_files = [root / name for name in names if (root / name).is_file()]
    if not profile_files:
        raise ValueError('Откройте официальный Minecraft Launcher хотя бы один раз, затем закройте его и повторите установку.')

    progress('Установка Fabric Loader…')
    fabric = download(f'https://meta.fabricmc.net/v2/versions/loader/{GAME}/{LOADER}/profile/json', 200_000)
    metadata = json.loads(fabric)
    if metadata.get('id') != VERSION or metadata.get('inheritsFrom') != GAME:
        raise ValueError('Fabric вернул сведения о другой версии Minecraft.')
    atomic_write(root / 'versions' / VERSION / f'{VERSION}.json', fabric)

    instance = root / 'catvisuals' / GAME
    progress('Установка модов…')
    install_mod(
        instance / 'mods' / MOD, MOD_HASH, 'sha256',
        'https://raw.githubusercontent.com/sad1devdiscord-tech/catclient-1.21.11/'
        f'1511c3ac94cc96e885a5025484ae4af5543b9034/{MOD}',
        Path(__file__).resolve().parents[1] / MOD,
    )
    install_mod(
        instance / 'mods' / API, API_HASH, 'sha1',
        'https://cdn.modrinth.com/data/P7dR8mSH/versions/p96k10UR/'
        'fabric-api-0.119.4%2B1.21.4.jar',
    )

    progress('Создание профиля Minecraft…')
    for path in profile_files:
        original = path.read_bytes()
        settings = json.loads(original.decode('utf-8-sig'))
        profiles = settings.setdefault('profiles', {})
        now = datetime.now(timezone.utc).isoformat(timespec='seconds')
        profile = profiles.setdefault(PROFILE, {
            'name': f'CatVisuals {GAME}', 'type': 'custom',
            'created': now, 'lastUsed': now, 'icon': 'Grass',
        })
        profile.update(lastVersionId=VERSION, gameDir=str(instance))
        updated = json.dumps(settings, ensure_ascii=False, indent=2).encode('utf-8') + b'\n'
        if path.read_bytes() != original:
            raise ValueError('Minecraft Launcher обновил профили. Закройте его и повторите установку.')
        if updated != original:
            atomic_write(path, updated)


def open_minecraft():
    if sys.platform == 'win32':
        for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
            folder = os.environ.get(variable)
            if folder:
                executable = Path(folder) / 'Minecraft Launcher/MinecraftLauncher.exe'
                if executable.is_file():
                    subprocess.Popen([str(executable)])
                    return
        subprocess.Popen(['explorer.exe', r'shell:AppsFolder\Microsoft.4297127D64EC6_8wekyb3d8bbwe!Minecraft'])
    elif sys.platform == 'darwin':
        subprocess.run(['open', '-a', 'Minecraft'], check=True)
    elif executable := shutil.which('minecraft-launcher'):
        subprocess.Popen([executable])
    elif shutil.which('flatpak'):
        subprocess.Popen(['flatpak', 'run', 'com.mojang.Minecraft'])
    else:
        raise ValueError('Откройте официальный Minecraft Launcher вручную.')
