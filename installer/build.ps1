$ErrorActionPreference = "Stop"
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 was not found. Install it from https://jrsoftware.org/isdl.php and run this script again."
}
& $iscc (Join-Path $PSScriptRoot "Clipper.iss")
if ($LASTEXITCODE -ne 0) { throw "The installer failed to build." }
Write-Output "Built dist\ClipperSetup.exe"
