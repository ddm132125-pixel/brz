@echo off
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py
%PY% -m pip install -r requirements.txt pyinstaller
%PY% -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name BRZGameOptimizer app.py
echo.
echo Listo: dist\BRZGameOptimizer.exe
pause
