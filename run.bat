@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv || goto fail
.venv\Scripts\python -m pip install -q -r requirements.txt || goto fail
.venv\Scripts\python gazecursor.py || goto fail
exit /b
:fail
echo Failed. Check that Python 3.12 is installed (python.org).
pause
