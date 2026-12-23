@echo off
REM Compilation : dist\Pointage.exe (aucun droit admin). Prerequis : Python 3.10+ et `pip install -r requirements.txt pyinstaller`.
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onefile --noconsole --name Pointage --icon pointage.ico ^
  --hidden-import pystray._win32 --hidden-import win32timezone --add-data "pointage.ico;." --add-data "img;img" pointage.py || exit /b 1
copy /y install.bat dist\ >nul & copy /y install.ps1 dist\ >nul & copy /y uninstall.bat dist\ >nul & copy /y uninstall.ps1 dist\ >nul
