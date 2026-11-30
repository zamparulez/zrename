@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================================
echo  ZRename - ambiente di sviluppo (Python + Tesseract)
echo ============================================================
where winget >nul 2>&1
if errorlevel 1 (
  echo winget non trovato: installa Python 3.12 e Tesseract a mano ^(vedi README^).
  pause & exit /b 1
)

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
if not defined PY (
  echo [1/3] Installo Python 3.12...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
) else (
  echo [1/3] Python gia' presente.
)
if not defined PY (
  echo Python installato ma non rilevato: chiudi questa finestra e rilancia il file.
  pause & exit /b 1
)

if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" (
  echo [2/3] Tesseract gia' presente.
) else if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" (
  echo [2/3] Tesseract gia' presente.
) else (
  echo [2/3] Installo Tesseract OCR...
  winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
)

echo [3/3] Creo ambiente e installo le librerie...
%PY% -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt || goto :err
echo.
echo Pronto. Avvia con run.bat oppure F5 in VS Code. Per l'.exe: build.bat
pause
exit /b 0
:err
echo ERRORE durante l'installazione.
pause
exit /b 1
