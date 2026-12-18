@echo off
cd /d "%~dp0"
py -3 -m venv .venv-build || exit /b 1
call .venv-build\Scripts\activate.bat || exit /b 1
python -m pip install -r requirements-desktop.txt "pyinstaller>=6,<7" || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name CatVisuals --add-data "hero.webp:." launcher.py || exit /b 1
if not exist dist\launcher-config.json copy launcher-config.example.json dist\launcher-config.json >nul
echo Ready: dist\CatVisuals.exe
