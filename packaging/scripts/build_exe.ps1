param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$projectRoot = Resolve-Path (Join-Path $root "..")
$spec = Join-Path $projectRoot "packaging\pyinstaller\dd_translate_helper.spec"

if ($Clean) {
    Remove-Item -Recurse -Force (Join-Path $projectRoot "build") -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force (Join-Path $projectRoot "dist") -ErrorAction SilentlyContinue
}

Write-Host "Spec: $spec"
python -m PyInstaller $spec --noconfirm

