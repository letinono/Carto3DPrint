@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if "%CARTOGEN_PORT%"=="" set CARTOGEN_PORT=8000

where python >nul 2>nul || (echo [ERREUR] Python 3.11+ introuvable. Installez-le depuis python.org & pause & exit /b 1)
where node >nul 2>nul || (echo [ERREUR] Node.js 20+ introuvable. Installez-le depuis nodejs.org & pause & exit /b 1)
where npm >nul 2>nul || (echo [ERREUR] npm introuvable. & pause & exit /b 1)
python -c "import sys; sys.exit(0 if sys.version_info>=(3,11) else 1)" || (echo [ERREUR] Python 3.11 ou plus recent requis. & pause & exit /b 1)

if not exist ".venv\Scripts\python.exe" (
  echo [1/5] Creation de l'environnement virtuel...
  python -m venv .venv || (echo [ERREUR] Creation du venv impossible. & pause & exit /b 1)
)
echo [2/5] Installation du backend...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -e "backend[dev]" || (echo [ERREUR] Installation du backend impossible. & pause & exit /b 1)

echo [3/5] Installation du frontend...
if not exist "frontend\node_modules" (
  pushd frontend
  call npm install || (popd & echo [ERREUR] npm install a echoue. & pause & exit /b 1)
  popd
)

echo [4/5] Police Great Vibes...
if not exist "backend\cartogen\fonts\*.ttf" (
  ".venv\Scripts\python.exe" scripts\install_font.py || echo [AVERTISSEMENT] Police non installee : la rose utilisera une police de repli.
)

rem Reconstruit le frontend quand le code a change (git pull) : version notee dans dist\.rev
set "REV="
for /f "delims=" %%r in ('git rev-parse HEAD 2^>nul') do set "REV=%%r"
set "BUILT="
if exist "frontend\dist\.rev" set /p BUILT=<"frontend\dist\.rev"
set "REBUILD=1"
if exist "frontend\dist\index.html" if defined REV if "%BUILT%"=="%REV%" set "REBUILD="
if defined REBUILD (
  echo [5/5] Construction du frontend...
  pushd frontend
  call npm install --no-audit --no-fund || (popd & echo [ERREUR] npm install a echoue. & pause & exit /b 1)
  call npm run build || (popd & echo [ERREUR] Build du frontend echoue. & pause & exit /b 1)
  popd
  if defined REV (echo %REV%)>"frontend\dist\.rev"
)

echo Cartogen demarre sur http://127.0.0.1:%CARTOGEN_PORT% (Ctrl+C pour arreter)
start "" http://127.0.0.1:%CARTOGEN_PORT%
".venv\Scripts\python.exe" -m uvicorn cartogen.api:app --host 127.0.0.1 --port %CARTOGEN_PORT%
endlocal
