# EXE Packaging Layout

This directory contains packaging assets for future EXE builds.

## Structure

- `../build_exe.bat`
  - Double-click/run build helper (uses `.venv` first, falls back to PATH `python`).
- `pyinstaller/dd_translate_helper.spec`
  - PyInstaller spec template for one-folder and one-file style builds.
- `scripts/build_exe.ps1`
  - PowerShell helper script (build execution is still optional).

## Notes

- Runtime writable files (`settings.json`, `.env`) are resolved by
  `translate_helper.core.app_paths`:
  - Source run: repository root
  - Frozen EXE run: `%APPDATA%/DD TranslateHelper`
  - Override: `DD_TRANSLATEHELPER_HOME`
