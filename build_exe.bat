@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --onefile --windowed --icon assets/icon.ico --collect-all mediapipe --collect-all uiautomation --add-data "assets;assets" --name GazeCursor gazecursor.py
echo Your app is in the dist folder.
pause
