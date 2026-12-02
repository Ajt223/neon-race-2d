@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Neon Race 2D - Permitir Firewall

net session >nul 2>&1
if errorlevel 1 (
    echo Solicitando permisos de administrador...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo Creando reglas de entrada en el Firewall de Windows...
echo.

if exist "%~dp0NeonRace2D.exe" (
    netsh advfirewall firewall delete rule name="Neon Race 2D (programa)" >nul 2>&1
    netsh advfirewall firewall add rule name="Neon Race 2D (programa)" dir=in action=allow program="%~dp0NeonRace2D.exe" enable=yes profile=private,domain
    echo Regla creada para NeonRace2D.exe
) else (
    echo No se encontro NeonRace2D.exe en esta carpeta.
    echo Si juegas con Python, permite python.exe o usa el puerto TCP 5000.
)

netsh advfirewall firewall delete rule name="Neon Race 2D (TCP 5000)" >nul 2>&1
netsh advfirewall firewall add rule name="Neon Race 2D (TCP 5000)" dir=in action=allow protocol=TCP localport=5000 profile=private,domain
echo Regla creada para TCP 5000.

echo.
echo Listo. Si usas otro puerto, agrega una regla para ese puerto
echo o permite la aplicacion desde el Firewall de Windows.
echo.
pause
