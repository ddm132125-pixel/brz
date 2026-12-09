@echo off
cd /d "%~dp0"
echo === BRZ Game Optimizer ===
set PY=
where py >nul 2>nul && set PY=py
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
  echo ERROR: no se encontro Python ni con "py" ni con "python".
  echo Reinstala Python 3.12 y marca "Add python.exe to PATH" en la primera pantalla.
  echo Si ya esta instalado, prueba abrir una consola NUEVA y escribir: python --version
  pause
  exit /b 1
)
echo Usando: %PY%
%PY% --version
echo Instalando dependencias (la primera vez tarda)...
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo ERROR instalando dependencias. Copia el mensaje de arriba y envialo.
  pause
  exit /b 1
)
echo Abriendo la app...
%PY% app.py
echo.
echo La app se cerro. Si hubo un error, esta arriba y en crash.log
pause
