@echo off
REM Installation utilisateur (sans droits admin). Double-clic.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
if errorlevel 1 (echo. & echo ECHEC de l'installation. & pause & exit /b 1)
timeout /t 3 >nul
