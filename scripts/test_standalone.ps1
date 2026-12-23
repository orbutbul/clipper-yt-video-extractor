# Copy the standalone package to a folder outside this repo, strip Python and
# repo tools from PATH, then start only that copy.
param(
    [string]$Source = "",
    [string]$Destination = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Source) {
    $Source = Join-Path $root "dist\ClipperStandalone"
}
if (-not $Destination) {
    $Destination = Join-Path $env:TEMP "ClipperIsolatedTest"
}

if (-not (Test-Path (Join-Path $Source "Clipper.exe"))) {
    throw "Build the standalone package first: .\Package Clipper.bat"
}

$health = $null
try {
    $health = Invoke-WebRequest -Uri "http://127.0.0.1:8734/health" -UseBasicParsing -TimeoutSec 1
} catch {
    $health = $null
}
if ($health -and $health.StatusCode -eq 200) {
    throw "Clipper is already running on port 8734. Close that window, then run this test again."
}

if (Test-Path $Destination) {
    Remove-Item -LiteralPath $Destination -Recurse -Force
}
Copy-Item -LiteralPath $Source -Destination $Destination -Recurse

$env:PYTHONPATH = ""
$env:PYTHONHOME = ""
$env:PYTHONDONTWRITEBYTECODE = "1"
$system32 = Join-Path $env:SystemRoot "System32"
$env:PATH = "$(Join-Path $Destination 'tools');$system32;$env:SystemRoot"

$exe = Join-Path $Destination "Clipper.exe"
$process = Start-Process -FilePath $exe -WorkingDirectory $Destination -PassThru
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $reply = Invoke-WebRequest -Uri "http://127.0.0.1:8734/health" -UseBasicParsing -TimeoutSec 1
        if ($reply.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        if ($process.HasExited) {
            break
        }
    }
}

if (-not $ready) {
    if (-not $process.HasExited) {
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
    }
    throw "The isolated Clipper copy did not answer on http://127.0.0.1:8734/health."
}

Write-Host "Isolated Clipper is running from $Destination"
Write-Host "Health check passed. Load the extension from $Destination\extension"
Write-Host "Close the Clipper window when you are done. The isolated folder can then be deleted."
