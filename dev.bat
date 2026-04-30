@echo off
echo [Anti-Gravity] 백엔드 + 프론트엔드 시작 중...

start "AG-Backend"  cmd /k "cd /d %~dp0 && uvicorn backend.main:app --reload --port 8000"
start "AG-Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"

echo 백엔드:   http://localhost:8000
echo 프론트엔드: http://localhost:3000
