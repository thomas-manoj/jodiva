@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt

if not exist ".env" (
  echo.
  echo WARNING: .env file missing. Copy env.example to .env and add LiveKit keys.
  echo.
)

uvicorn main:app --host 0.0.0.0 --port 8000 --reload