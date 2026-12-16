$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
py -3 -m pip install -r requirements.txt pytest -q
Write-Output "Running Clipper against real YouTube videos..."
py -3 -m pytest -m live -q -o addopts=
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "Live tests finished. Temp clip files were deleted."
