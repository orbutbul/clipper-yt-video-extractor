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

function Find-Python {
    if (Have-Command "py") {
        & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
        if ($LASTEXITCODE -eq 0) { return "py" }
    }
    if (Have-Command "python") {
        & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
        if ($LASTEXITCODE -eq 0) { return "python" }
    }
    return ""
}

if ($Firefox) {
    $python = Find-Python
    if (-not $python) {
        Write-Warning "Python 3.11 or newer was not found, so Clipper could not look up this PC's browser."
    } else {
        $finder = Join-Path $InstallDir "scripts\find_browser.py"
        if ($python -eq "py") {
            & py -3 $finder
        } else {
            & python $finder
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "Firefox was not found. Install the Clipper add-on after Firefox is installed."
        } else {
            Write-Output "Install the unsigned Clipper add-on in Firefox. Clipper does not write files into the Firefox install folder."
        }
    }
}

if ($User) {
    $python = Find-Python
    if (-not $python) {
        throw "Python 3.11 or newer was not found. Install it from python.org, then run this installer again."
    }
    if ($python -eq "py") {
        & py -3 (Join-Path $InstallDir "scripts\install.py") --snapshot-only
    } else {
        & python (Join-Path $InstallDir "scripts\install.py") --snapshot-only
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not record the tools already on this computer." }
    if ($python -eq "py") {
        & py -3 -m pip install -r (Join-Path $InstallDir "requirements.txt")
    } else {
        & python -m pip install -r (Join-Path $InstallDir "requirements.txt")
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not install Clipper's Python packages." }
    foreach ($name in @("yt-dlp.exe", "ffmpeg.exe", "qjs.exe")) {
        $tool = Join-Path $InstallDir "tools\$name"
        if (-not (Test-Path $tool)) { throw "Clipper is missing $name." }
    }
    & (Join-Path $InstallDir "scripts\build-native-host.ps1")
    if ($LASTEXITCODE -ne 0) { throw "Could not register the browser helper." }
    if ($python -eq "py") {
        & py -3 (Join-Path $InstallDir "scripts\pack-extension.py")
    } else {
        & python (Join-Path $InstallDir "scripts\pack-extension.py")
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not pack the Clipper add-on." }
}
