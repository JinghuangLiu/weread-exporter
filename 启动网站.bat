@echo off
cd /d "%~dp0"

set "PY=C:\Users\Administrator\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

set "PATH=%PATH%;C:\Program Files\Google\Chrome\Application"
set PYTHONIOENCODING=utf-8

echo.
echo   WeRead Exporter Web Server
echo   URL: http://127.0.0.1:8080
echo   Close this window to stop the server.
echo.

"%PY%" -m uvicorn webapp:app --host 127.0.0.1 --port 8080

echo.
echo Server stopped.
pause
