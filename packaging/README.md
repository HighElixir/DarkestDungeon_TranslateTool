# EXE Packaging Layout

This directory contains packaging assets for future EXE builds.

## Structure

- `../build_exe.bat`
  - Double-click/run build helper.
  - Uses `.venv` first, then `py -3`, then PATH `python`.
  - Supports:
    - `clean`
    - `open`
    - `--no-pause`
- `pyinstaller/dd_translate_helper.spec`
  - PyInstaller spec template for one-folder and one-file style builds.
- `scripts/build_exe.ps1`
  - PowerShell helper script (build execution is still optional).

## Notes

- Runtime writable files (`settings.json`, `.env`) are resolved by
  `translate_helper.core.app_paths`:
  - Source run: repository root
  - Frozen EXE run: `%APPDATA%/DD TranslateTools`
  - Override: `DD_TRANSLATETOOLS_HOME`
