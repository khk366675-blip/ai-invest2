@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..") do set "ROOT_DIR=%%~fI"
cd /d "%ROOT_DIR%" || exit /b 1

set "PYTHON=%ROOT_DIR%\.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo [FAIL] Python venv not found: %PYTHON%
  exit /b 1
)

if not exist "logs\daily_run" mkdir "logs\daily_run"
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "STAMP=%%I"
set "LOG_FILE=logs\daily_run\%STAMP%_daily_run.log"

call :log "[START] Daily operation started"
call :log "Root: %ROOT_DIR%"
call :log "Log: %LOG_FILE%"

call :log "[1/3] Running Radar..."
"%PYTHON%" run_radar.py --radar all --include-high-risk >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
  set "STEP_CODE=!ERRORLEVEL!"
  call :log "[FAIL] Radar failed with exit code !STEP_CODE!"
  call :log "Log: %LOG_FILE%"
  exit /b 1
)
call :log "[OK] Radar completed"

call :log "[2/3] Refreshing operation board..."
"%PYTHON%" -m operations.refresh_board --cleanup-generated --market-regime auto >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
  set "STEP_CODE=!ERRORLEVEL!"
  call :log "[FAIL] refresh_board failed with exit code !STEP_CODE!"
  call :log "Log: %LOG_FILE%"
  exit /b 1
)
call :log "[OK] refresh_board completed"

call :log "[3/3] Saving history snapshot..."
"%PYTHON%" -m history.snapshot save --overwrite >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
  set "STEP_CODE=!ERRORLEVEL!"
  call :log "[FAIL] history snapshot failed with exit code !STEP_CODE!"
  call :log "Log: %LOG_FILE%"
  exit /b 1
)
call :log "[OK] snapshot saved"

call :log "[DONE] Daily operation completed"
call :log "Log: %LOG_FILE%"
exit /b 0

:log
echo %~1
if defined LOG_FILE >> "%LOG_FILE%" echo %~1
exit /b 0
