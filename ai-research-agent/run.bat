@echo off
REM Example: set env vars then run server
REM Set your keys for this session (do NOT commit keys)
set SERPAPI_API_KEY=your_serpapi_key_here
set OPENAI_API_KEY=your_openai_key_here

REM Activate venv if you created one, else run directly:
REM call .venv\Scripts\activate

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
pause
