@echo off
setlocal EnableExtensions

set "ROOT=%~dp0"
set "SPEC=%ROOT%packaging\pyinstaller\dd_translate_helper.spec"
set "PYTHON_EXE=%ROOT%.venv\Scripts\python.exe"
set "CLEAN=0"

if /I "%~1"=="clean" set "CLEAN=1"
if /I "%~1"=="--clean" set "CLEAN=1"

if not exist "%SPEC%" (
  echo [ERROR] Spec file not found: "%SPEC%"
  pause
  exit /b 1
)

if not exist "%PYTHON_EXE%" (
  set "PYTHON_EXE=python"
)

"%PYTHON_EXE%" --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found.
  echo Install Python or create ".venv" and try again.
  pause
  exit /b 1
)

"%PYTHON_EXE%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] PyInstaller is not installed for "%PYTHON_EXE%".
  echo Run: "%PYTHON_EXE%" -m pip install pyinstaller
  pause
  exit /b 1
)

if "%CLEAN%"=="1" (
  if exist "%ROOT%build" rmdir /s /q "%ROOT%build"
  if exist "%ROOT%dist" rmdir /s /q "%ROOT%dist"
)

echo [INFO] Python: %PYTHON_EXE%
echo [INFO] Spec  : %SPEC%

pushd "%ROOT%" >nul
"%PYTHON_EXE%" -m PyInstaller "%SPEC%" --noconfirm
set "RC=%errorlevel%"
popd >nul

if not "%RC%"=="0" (
  echo.
  echo [ERROR] EXE build failed with code %RC%.
  pause
  exit /b %RC%
)

echo.
echo [OK] Build finished.
echo [OUT] "%ROOT%dist\DDTranslateHelper.exe"
pause
exit /b 0
