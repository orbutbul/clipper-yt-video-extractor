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
        Write-Warning "Firefox was not found in $firefox. The add-on was not registered."
    } else {
    $root = $InstallDir.TrimEnd('\').Replace('\', '\\')
    $template = Get-Content -Raw (Join-Path $InstallDir "firefox\clipper.cfg")
    $cfg = $template.Replace("__CLIPPER_ROOT__", $root)
    $prefDir = Join-Path $firefox "defaults\pref"
    New-Item -ItemType Directory -Path $prefDir -Force | Out-Null
    Copy-Item -Force (Join-Path $InstallDir "firefox\clipper-autoconfig.js") (Join-Path $prefDir "clipper-autoconfig.js")
    Set-Content -Path (Join-Path $firefox "clipper.cfg") -Value $cfg -Encoding ASCII
    Write-Output "Firefox will load Clipper the next time it starts."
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
