@echo off
setlocal
chcp 65001 >nul
cd /d %~dp0

echo [NANRAH] Checking Python 3.12+
py -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 goto python_error

if not exist .venv\Scripts\python.exe (
  py -m venv .venv
  if errorlevel 1 goto setup_error
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto setup_error
python -m pip install -r requirements.txt
if errorlevel 1 goto setup_error
python manage.py makemigrations api
if errorlevel 1 goto setup_error
python manage.py migrate
if errorlevel 1 goto setup_error
python manage.py seed_demo
if errorlevel 1 goto setup_error

echo.
echo [NANRAH] Setup completed. Run run.bat to start the platform.
pause
exit /b 0

:python_error
echo [ERROR] Python 3.12 or newer is required. Install Python and enable the py launcher.
pause
exit /b 1

:setup_error
echo [ERROR] Setup failed. Check Python, Internet access, and the error above.
pause
exit /b 1
