@echo off
setlocal
cd /d "%~dp0"

for /f %%d in ('powershell -NoProfile -Command "(Get-Date).DayOfWeek"') do set DOW=%%d
if /i "%DOW%"=="Saturday" exit /b 0
if /i "%DOW%"=="Sunday" exit /b 0

if not exist "logs" mkdir logs

set "LOG=logs\agendamento_%date:~-4,4%%date:~-7,2%%date:~-10,2%.log"
echo [%date% %time%] Inicio >> "%LOG%"

call "%~dp0venv\Scripts\activate.bat"
set PYTHONIOENCODING=utf-8

python agendamento_10h.py %* >> "%LOG%" 2>&1
set "RC=%errorlevel%"

echo [%date% %time%] Fim codigo=%RC% >> "%LOG%"
exit /b %RC%
