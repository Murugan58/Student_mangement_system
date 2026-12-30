@echo off
title EduPulse Student Management System Launcher
cd /d "%~dp0"

set "URL=http://127.0.0.1:8000/"
set "CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe"

:: Check if Django server is already listening on port 8000
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if %errorlevel% neq 0 (
    echo Starting EduPulse Student Management Server...
    start "EduPulse Django Server" /min "%~dp0.venv\Scripts\python.exe" "%~dp0manage.py" runserver 127.0.0.1:8000
    timeout /t 3 /nobreak >nul
) else (
    echo Server is already running on port 8000!
)

:: Open website in Google Chrome (or default browser if Chrome path not found)
echo Opening %URL% in Google Chrome...
if exist "%CHROME%" (
    start "" "%CHROME%" "%URL%"
) else (
    start "" "%URL%"
)

exit /b 0
