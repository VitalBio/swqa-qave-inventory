@echo off
rem Build "The Armoury.exe" into dist\The Armoury\  (run on a Windows PC with Python 3 installed)
cd /d "%~dp0\.."
if not exist .venv python -m venv .venv
.venv\Scripts\pip install -q -r requirements.txt pyinstaller pillow
.venv\Scripts\pyinstaller --noconfirm --clean --log-level WARN --windowed --name "The Armoury" --icon "%CD%\assets\icon.png" --add-data "%CD%\assets\icon.png;assets" --paths src --specpath build src\qave_inventory.py
echo Built dist\The Armoury\The Armoury.exe
