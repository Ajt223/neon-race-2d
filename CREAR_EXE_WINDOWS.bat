@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Neon Race 2D - Crear EXE

where py >nul 2>nul
if not errorlevel 1 (
    set "PY=py"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo No se encontro Python.
        echo Instala Python 3.10 o superior desde https://www.python.org/downloads/
        echo.
        pause
        exit /b 1
    )
    set "PY=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    %PY% -m venv .venv
    if errorlevel 1 goto error
)

echo Instalando dependencias y PyInstaller...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto error

echo.
echo Generando dist\NeonRace2D.exe ...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --onefile --noconsole --name NeonRace2D main.py
if errorlevel 1 goto error

echo.
echo Listo. El ejecutable esta en: dist\NeonRace2D.exe
echo Puedes copiarlo a otro PC Windows y ejecutarlo sin instalar Python.
echo.
pause
exit /b 0

:error
echo.
echo Ocurrio un error al crear el ejecutable.
pause
exit /b 1
