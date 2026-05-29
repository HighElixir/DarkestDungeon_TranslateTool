@echo off
setlocal EnableExtensions

set "ROOT=%~dp0"
set "PYTHON_EXE=%ROOT%.venv\Scripts\python.exe"
set "APP=%ROOT%translate_helper\APP.py"

if not exist "%PYTHON_EXE%" (
  echo [ERROR] Python not found: "%PYTHON_EXE%"
  echo Create the virtual environment first, then install dependencies.
  pause
  exit /b 1
)

if not exist "%APP%" (
  echo [ERROR] App file not found: "%APP%"
  pause
  exit /b 1
)

pushd "%ROOT%" >nul
"%PYTHON_EXE%" -m translate_helper.APP
set "RC=%errorlevel%"
popd >nul

if not "%RC%"=="0" (
  echo.
  echo [ERROR] App exited with code %RC%.
  pause
)

exit /b %RC%
