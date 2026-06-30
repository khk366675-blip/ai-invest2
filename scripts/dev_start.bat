@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "ROOT_DIR=%%~fI"
cd /d "%ROOT_DIR%" || exit /b 1

set "PYTHON=%ROOT_DIR%\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo [FAIL] Python venv not found: %PYTHON%
  exit /b 1
)

if not exist "%ROOT_DIR%\frontend" (
  echo [FAIL] frontend directory not found: %ROOT_DIR%\frontend
  exit /b 1
)

echo [INFO] Starting local development servers in separate windows.
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:3000
echo If a port is already in use, close the existing server manually.
echo.

start "ai-invest backend" /D "%ROOT_DIR%" cmd /k ""%PYTHON%" -m uvicorn backend.main:app --reload --port 8000"
start "ai-invest frontend" /D "%ROOT_DIR%\frontend" cmd /k "npm run dev"

exit /b 0
