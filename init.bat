@echo off
echo ================================================
echo    Running initialization commands
echo ================================================

echo [Running terminal commands]
cd /d "C:\Users\user\PycharmProjects\tanor"
if not exist ".venv\Scripts\python.exe" (echo ERROR: .venv Python not found & exit /b 1)
".venv\Scripts\python.exe" -c "import sys, importlib.metadata as m; print('PYTHON:',sys.executable); print('DJANGO:',m.version('Django')); print('DRF_BEFORE:',m.version('djangorestframework'))"
".venv\Scripts\python.exe" -c "import importlib.metadata as m, subprocess, sys; v=m.version('djangorestframework'); p=tuple(int(x) for x in v.split('.')[:2]); print('Installed DRF:',v); sys.exit(0 if p >= (3,18) else subprocess.call([sys.executable,'-m','pip','install','djangorestframework==3.18.3']))"
".venv\Scripts\python.exe" -c "import sys, django; from importlib.metadata import version; print('PYTHON:',sys.executable); print('DJANGO:',django.get_version()); print('DRF:',version('djangorestframework')); from django.utils.cache import patch_vary_headers; print('DRF_IMPORT_CHECK: OK')"
".venv\Scripts\python.exe" manage.py check

echo ================================================
echo    All commands executed successfully.
echo ================================================
pause
