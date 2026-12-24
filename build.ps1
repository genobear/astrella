# Builds the installer into the project folder. The release workflow gives it a version, which makes
# Astrella-Setup.exe. Without one it makes Astrella-Dev-Setup.exe: an app of its own, beside the
# released one, which has the version of the last release and never updates itself.
param([string]$Version)
$ErrorActionPreference = 'Stop'
$setup = 'Astrella-Setup'
$options = @()
if (-not $Version) {
    $tag = git -C $PSScriptRoot describe --tags --abbrev=0 --match 'v*'
    $Version = if ($tag) { $tag.TrimStart('v') } else { '0.0.0' }
    $setup = 'Astrella-Dev-Setup'
    # "name" is the folder it is installed in. It must not start with "astrella": an installer closes
    # every program whose path starts with its own folder, so a release would close this one too.
    $options = '-c.extraMetadata.name=dev-astrella', '-c.extraMetadata.productName=Astrella Dev',
        '-c.appId=com.genobear.astrella.dev', "-c.nsis.uninstallDisplayName=Astrella dev_$Version",
        "-c.nsis.artifactName=$setup-$Version.exe"
}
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
    npm.cmd run pack -- "-c.extraMetadata.version=$Version" $options
    if ($LASTEXITCODE) { throw 'Building the window failed' }
} finally { Pop-Location }
Copy-Item "$PSScriptRoot\build\app\$setup-$Version.exe" "$PSScriptRoot\$setup.exe" -Force
Write-Output "Built $PSScriptRoot\$setup.exe, version $Version"
