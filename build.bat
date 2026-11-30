@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo === Build di ZRename.exe con PyInstaller ===
pyinstaller --noconfirm --clean --windowed --name ZRename --icon assets\icon.ico ^
  --add-data "assets;assets" --collect-data sv_ttk --collect-all pymupdf main.py || goto :err
echo.
echo Creato: dist\ZRename\ZRename.exe
echo Per un installer: installa Inno Setup 6 e apri installer\ZRename.iss (vedi README).
pause
exit /b 0
:err
echo Build fallita.
pause
exit /b 1
