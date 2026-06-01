@echo off
setlocal EnableExtensions

set "ROOT=%~dp0"
set "SPEC=%ROOT%packaging\pyinstaller\dd_translate_helper.spec"
set "CLEAN=0"
set "OPEN_OUT=0"
set "NO_PAUSE=0"
set "SHOW_HELP=0"
set "UNKNOWN_ARG="
set "PYTHON_CMD="
set "PYTHON_ARGS="
set "DIST_EXE=%ROOT%dist\DDTranslateTools.exe"

:parse_args
if "%~1"=="" goto after_args
if /I "%~1"=="clean" set "CLEAN=1" & shift & goto parse_args
if /I "%~1"=="--clean" set "CLEAN=1" & shift & goto parse_args
if /I "%~1"=="open" set "OPEN_OUT=1" & shift & goto parse_args
if /I "%~1"=="--open" set "OPEN_OUT=1" & shift & goto parse_args
if /I "%~1"=="--no-pause" set "NO_PAUSE=1" & shift & goto parse_args
if /I "%~1"=="--help" set "SHOW_HELP=1" & shift & goto parse_args
if /I "%~1"=="-h" set "SHOW_HELP=1" & shift & goto parse_args
if /I "%~1"=="/?" set "SHOW_HELP=1" & shift & goto parse_args

set "UNKNOWN_ARG=%~1"
shift
goto parse_args

:after_args
if defined UNKNOWN_ARG (
  echo [ERROR] Unknown option: %UNKNOWN_ARG%
  echo.
  goto usage
)
if "%SHOW_HELP%"=="1" goto usage

if not exist "%SPEC%" (
  echo [ERROR] Spec file not found: "%SPEC%"
  call :maybe_pause
  exit /b 1
)

if exist "%ROOT%.venv\Scripts\python.exe" set "PYTHON_CMD=%ROOT%.venv\Scripts\python.exe"
if not defined PYTHON_CMD (
  py -3 --version >nul 2>&1
  if not errorlevel 1 (
    set "PYTHON_CMD=py"
    set "PYTHON_ARGS=-3"
  )
)
if not defined PYTHON_CMD set "PYTHON_CMD=python"

"%PYTHON_CMD%" %PYTHON_ARGS% --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found.
  echo Install Python or create ".venv" and try again.
  call :maybe_pause
  exit /b 1
)

"%PYTHON_CMD%" %PYTHON_ARGS% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] PyInstaller is not installed for "%PYTHON_CMD%" %PYTHON_ARGS%.
  echo Run: "%PYTHON_CMD%" %PYTHON_ARGS% -m pip install pyinstaller
  call :maybe_pause
  exit /b 1
)

if "%CLEAN%"=="1" (
  if exist "%ROOT%build" rmdir /s /q "%ROOT%build"
  if exist "%ROOT%dist" rmdir /s /q "%ROOT%dist"
)

echo [INFO] Python: %PYTHON_CMD% %PYTHON_ARGS%
echo [INFO] Spec  : %SPEC%

pushd "%ROOT%" >nul
"%PYTHON_CMD%" %PYTHON_ARGS% -m PyInstaller "%SPEC%" --noconfirm
set "RC=%errorlevel%"
popd >nul

if not "%RC%"=="0" (
echo.
echo [ERROR] EXE build failed with code %RC%.
  call :maybe_pause
  exit /b %RC%
)

if not exist "%DIST_EXE%" (
  echo.
  echo [ERROR] Build finished but output was not found.
  echo [EXPECTED] "%DIST_EXE%"
  call :maybe_pause
  exit /b 1
)

echo.
echo [OK] Build finished.
echo [OUT] "%DIST_EXE%"

if "%OPEN_OUT%"=="1" (
  if exist "%ROOT%dist" start "" "%ROOT%dist"
)

call :maybe_pause
exit /b 0

:maybe_pause
if "%NO_PAUSE%"=="1" exit /b 0
pause
exit /b 0

:usage
echo Usage: build_exe.bat [clean] [open] [--no-pause]
echo.
echo   clean        Delete build/ and dist/ before building
echo   open         Open the dist folder after a successful build
echo   --no-pause   Do not wait for a key press on exit
call :maybe_pause
if defined UNKNOWN_ARG exit /b 1
exit /b 0
