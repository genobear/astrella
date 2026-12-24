# Builds Astrella.exe into the project folder, or into -Out. Close the app first.
param([string]$Out = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot 'src'
$work = Join-Path $env:TEMP 'astrella-build'
$python = "$work\venv\Scripts\python.exe"
if (-not (Test-Path $python)) { python -m venv "$work\venv" }
& $python -m pip install -q --disable-pip-version-check -r "$PSScriptRoot\requirements.txt" pyinstaller==6.22.3
if ($LASTEXITCODE) { throw 'Could not install the build tools' }
& $python -m unittest discover -s "$PSScriptRoot\tests"
if ($LASTEXITCODE) { throw 'Tests failed' }
& $python -m PyInstaller --noconfirm --onefile --windowed --log-level WARN --name Astrella `
    --icon "$src\astrella.ico" --add-data "$src\astrella.ico;." --paths $src `
    --distpath $Out --workpath "$work\build" --specpath $work "$src\app.py"
if ($LASTEXITCODE) { throw 'Build failed' }
Write-Output "Built $Out\Astrella.exe"
