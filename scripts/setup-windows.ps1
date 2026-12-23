param(
    [Parameter(Mandatory = $true)]
    [string]$InstallDir,
    [switch]$Firefox,
    [switch]$User
)

$ErrorActionPreference = "Stop"
$InstallDir = (Resolve-Path $InstallDir).Path

function Have-Command([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

if ($Firefox) {
    $firefox = Join-Path ${env:ProgramFiles} "Mozilla Firefox"
    $firefoxExe = Join-Path $firefox "firefox.exe"
    if (-not (Test-Path $firefoxExe)) {
        Write-Warning "Firefox was not found in $firefox. Install the signed Clipper add-on after Firefox is installed."
    } else {
        Write-Output "Install the signed Clipper add-on in Firefox. A signed add-on stays installed after Firefox restarts."
    }
}

if ($User) {
    if (-not (Have-Command "py")) {
        throw "Python 3 was not found. Install it from python.org, then run this installer again."
    }
    & py -3 (Join-Path $InstallDir "scripts\install.py") --snapshot-only
    if ($LASTEXITCODE -ne 0) { throw "Could not record the tools already on this computer." }
    & py -3 -m pip install -r (Join-Path $InstallDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Could not install Clipper's Python packages." }
    foreach ($name in @("yt-dlp.exe", "ffmpeg.exe", "qjs.exe")) {
        $tool = Join-Path $InstallDir "tools\$name"
        if (-not (Test-Path $tool)) { throw "Clipper is missing $name." }
    }
    & (Join-Path $InstallDir "scripts\build-native-host.ps1")
    if ($LASTEXITCODE -ne 0) { throw "Could not register the Firefox helper." }
}
