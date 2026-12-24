# Builds the installer, Astrella-Setup.exe, into the project folder. The release workflow gives it a
# version; without one it is 0.0.0, which never replaces itself with a release.
param([string]$Version = '0.0.0')
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot 'src'
$work = Join-Path $env:TEMP 'astrella-build'
$python = "$work\venv\Scripts\python.exe"
if (-not (Test-Path $python)) { python -m venv "$work\venv" }
& $python -m pip install -q --disable-pip-version-check -r "$PSScriptRoot\requirements.txt" pyinstaller==6.22.3
if ($LASTEXITCODE) { throw 'Could not install the build tools' }
& $python -m unittest discover -s "$PSScriptRoot\tests"
if ($LASTEXITCODE) { throw 'Tests failed' }

# the engine, a folder that goes inside the app
& $python -m PyInstaller --noconfirm --onedir --console --log-level WARN --name engine `
    --icon "$src\astrella.ico" --paths $src `
    --distpath "$PSScriptRoot\build" --workpath "$work\build" --specpath $work "$src\engine.py"
if ($LASTEXITCODE) { throw 'Building the engine failed' }

# the window, with the engine inside
Push-Location "$PSScriptRoot\ui"
try {
    npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Could not install the interface packages' }
    npm.cmd run pack -- "-c.extraMetadata.version=$Version"
    if ($LASTEXITCODE) { throw 'Building the window failed' }
} finally { Pop-Location }
Copy-Item "$PSScriptRoot\build\app\Astrella-Setup-$Version.exe" "$PSScriptRoot\Astrella-Setup.exe" -Force
Write-Output "Built $PSScriptRoot\Astrella-Setup.exe, version $Version"
