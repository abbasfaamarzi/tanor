@echo off
setlocal
chcp 65001 >nul
cd /d %~dp0

if not exist .venv\Scripts\python.exe (
  echo [NANRAH] Virtual environment not found. Running setup first...
  call setup.bat
  if errorlevel 1 exit /b 1
)
call .venv\Scripts\activate.bat
python manage.py migrate
if errorlevel 1 goto run_error
python manage.py seed_demo
if errorlevel 1 goto run_error
python manage.py runserver 127.0.0.1:8000
exit /b 0

:run_error
echo [ERROR] Could not prepare the database. Run setup.bat and review the output.
pause
exit /b 1
