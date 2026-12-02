@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Neon Race 2D - Lanzador

where py >nul 2>nul
if not errorlevel 1 (
    set "PY=py"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo No se encontro Python.
        echo Instala Python 3.10 o superior desde https://www.python.org/downloads/
        echo Marca la opcion "Add Python to PATH" durante la instalacion.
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

echo Instalando/verificando pygame...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error

echo.
echo Iniciando Neon Race 2D...
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto error

exit /b 0

:error
echo.
echo Ocurrio un error. Revisa los mensajes anteriores.
pause
exit /b 1
