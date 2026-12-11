@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env
where ffmpeg >nul 2>&1 || (echo FFmpeg missing from PATH & pause & exit /b 1)
where ffprobe >nul 2>&1 || (echo FFprobe missing from PATH & pause & exit /b 1)
cd backend
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
start "AI Studio Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
cd ..\frontend
call npm install || exit /b 1
start "AI Studio Frontend" cmd /k "npm run dev"
start "" http://localhost:5173
