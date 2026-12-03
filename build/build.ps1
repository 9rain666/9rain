# Build the Windows executable and immediately self-test it.
#
#   powershell -ExecutionPolicy Bypass -File build\build.ps1
#
# Output: build\dist\9rain\9rain.exe  (onedir)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host '==> syncing environment'
uv sync --all-extras | Out-Host

Write-Host '==> running tests'
uv run pytest tests -q | Out-Host

Write-Host '==> packaging'
uv run pyinstaller build/docx-naturalizer.spec --noconfirm --clean --distpath build/dist --workpath build/work | Out-Host

$exe = Join-Path $root 'build\dist\9rain\9rain.exe'
if (-not (Test-Path $exe)) { throw "packaging failed: $exe not found" }

$size = [math]::Round((Get-ChildItem (Split-Path $exe) -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "==> bundle size: $size MB"

Write-Host '==> cold-start self-test'
& $exe --selftest
if ($LASTEXITCODE -ne 0) { throw "self-test failed with exit code $LASTEXITCODE" }

Write-Host '==> done'
