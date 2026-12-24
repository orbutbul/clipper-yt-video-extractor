# Rebuild ClipperSetup.exe from the current source.
# Re-run this after any Clipper change:
#   .\installer\build.ps1
# Re-download the pinned tools after bumping installer\tools.json:
#   .\installer\build.ps1 -RefreshTools

param(
    [switch]$RefreshTools,
    [switch]$SkipUi
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$uiDir = Join-Path $root "ui"
$toolsDir = Join-Path $root "tools"
$cacheDir = Join-Path $PSScriptRoot "cache"
$pinsPath = Join-Path $PSScriptRoot "tools.json"
$stampPath = Join-Path $toolsDir ".stamp"
$distDir = Join-Path $root "dist"
$setupPath = Join-Path $distDir "ClipperSetup.exe"

function Find-Iscc {
    @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
}

function Ensure-InnoSetup {
    $iscc = Find-Iscc
    if ($iscc) { return $iscc }
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "Inno Setup 6 was not found. Install it from https://jrsoftware.org/isdl.php and run this script again."
    }
    Write-Output "Installing Inno Setup 6..."
    & winget install --id JRSoftware.InnoSetup -e --accept-package-agreements --accept-source-agreements
    $iscc = Find-Iscc
    if (-not $iscc) {
        throw "Inno Setup 6 was not found after the winget install. Install it from https://jrsoftware.org/isdl.php and run this script again."
    }
    return $iscc
}

function Get-RemoteFile([string]$Url, [string]$OutFile) {
    $part = "$OutFile.part"
    if (Test-Path $part) { Remove-Item -Force $part }
    Write-Output "Downloading $Url"
    Invoke-WebRequest -Uri $Url -OutFile $part -UseBasicParsing
    Move-Item -Force $part $OutFile
}

function Test-ToolsReady($pins) {
    foreach ($name in @($pins.ytDlp.file, $pins.quickjs.file) + @($pins.ffmpeg.files)) {
        if (-not (Test-Path (Join-Path $toolsDir $name))) { return $false }
    }
    if (-not (Test-Path $stampPath)) { return $false }
    return ((Get-Content -Raw $stampPath).Trim() -eq (Get-Content -Raw $pinsPath).Trim())
}

function Ensure-Tools {
    $pins = Get-Content -Raw $pinsPath | ConvertFrom-Json
    New-Item -ItemType Directory -Path $toolsDir -Force | Out-Null
    New-Item -ItemType Directory -Path $cacheDir -Force | Out-Null
    if (-not $RefreshTools -and (Test-ToolsReady $pins)) {
        Write-Output "Using cached tools yt-dlp $($pins.ytDlp.version), ffmpeg $($pins.ffmpeg.version), QuickJS $($pins.quickjs.version)."
        return
    }

    $ytOut = Join-Path $toolsDir $pins.ytDlp.file
    Get-RemoteFile $pins.ytDlp.url $ytOut

    $qjsOut = Join-Path $toolsDir $pins.quickjs.file
    Get-RemoteFile $pins.quickjs.url $qjsOut

    $zipName = "ffmpeg-$($pins.ffmpeg.version)-essentials_build.zip"
    $zipPath = Join-Path $cacheDir $zipName
    if ($RefreshTools -or -not (Test-Path $zipPath)) {
        Get-RemoteFile $pins.ffmpeg.url $zipPath
    } else {
        Write-Output "Using cached $zipName"
    }
    $extractDir = Join-Path $cacheDir "ffmpeg-$($pins.ffmpeg.version)"
    if (Test-Path $extractDir) { Remove-Item -Recurse -Force $extractDir }
    Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
    foreach ($name in $pins.ffmpeg.files) {
        $found = Get-ChildItem -Path $extractDir -Recurse -Filter $name | Select-Object -First 1
        if (-not $found) { throw "The ffmpeg archive did not contain $name." }
        Copy-Item -Force $found.FullName (Join-Path $toolsDir $name)
    }

    foreach ($name in @($pins.ytDlp.file, $pins.quickjs.file) + @($pins.ffmpeg.files)) {
        $path = Join-Path $toolsDir $name
        if (-not (Test-Path $path)) { throw "Tool $name was not prepared." }
    }
    Set-Content -Path $stampPath -Value (Get-Content -Raw $pinsPath) -Encoding UTF8
    Write-Output "Prepared tools yt-dlp $($pins.ytDlp.version), ffmpeg $($pins.ffmpeg.version), QuickJS $($pins.quickjs.version)."
}

function Build-Ui {
    if ($SkipUi) {
        if (-not (Test-Path (Join-Path $uiDir "dist\index.html"))) {
            throw "ui\dist is missing. Run the build without -SkipUi."
        }
        Write-Output "Skipping the window build."
        return
    }
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw "npm was not found. Install Node.js on this build machine, then run this script again."
    }
    Push-Location $uiDir
    try {
        if (-not (Test-Path "node_modules")) {
            Write-Output "Installing window packages..."
            npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
        }
        Write-Output "Building the Clipper window..."
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "The window build failed." }
    } finally {
        Pop-Location
    }
    if (-not (Test-Path (Join-Path $uiDir "dist\index.html"))) {
        throw "The window build did not produce ui\dist\index.html."
    }
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$iscc = Ensure-InnoSetup
if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3 was not found. The installer build uses it to refresh the Clipper icons."
}
& py -3 -c "import PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    & py -3 -m pip install pillow
    if ($LASTEXITCODE -ne 0) { throw "Pillow is needed to build the Clipper icons." }
}
& py -3 (Join-Path $root "scripts\make-icons.py")
if ($LASTEXITCODE -ne 0) { throw "The icon build failed." }
Ensure-Tools
Build-Ui
& py -3 (Join-Path $root "scripts\pack-extension.py")
if ($LASTEXITCODE -ne 0) { throw "The add-on pack failed." }
New-Item -ItemType Directory -Path $distDir -Force | Out-Null
if (Test-Path $setupPath) { Remove-Item -Force $setupPath }
& $iscc (Join-Path $PSScriptRoot "Clipper.iss")
if ($LASTEXITCODE -ne 0) { throw "The installer failed to build." }
if (-not (Test-Path $setupPath)) { throw "ClipperSetup.exe was not produced." }
Write-Output "Built dist\ClipperSetup.exe"
