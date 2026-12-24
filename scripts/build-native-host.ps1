$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$hostDir = Join-Path $root "host"
$windowsDir = Join-Path $hostDir "windows"
$hidden = Join-Path $root "hidden-bin"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) {
  throw "csc.exe was not found. Install .NET Framework 4 developer tools."
}

New-Item -ItemType Directory -Path $hidden -Force | Out-Null
$hostExe = Join-Path $windowsDir "clipper-host.exe"
$hiddenFfmpeg = Join-Path $hidden "ffmpeg.exe"
& $csc /nologo /target:winexe "/out:$hostExe" (Join-Path $windowsDir "host-launcher.cs")
if ($LASTEXITCODE -ne 0) { throw "clipper-host.exe failed to build." }
& $csc /nologo /target:winexe "/out:$hiddenFfmpeg" (Join-Path $windowsDir "hidden-run.cs")
if ($LASTEXITCODE -ne 0) { throw "hidden ffmpeg launcher failed to build." }
Remove-Item -Force (Join-Path $hidden "ffprobe.exe") -ErrorAction SilentlyContinue
Remove-Item -Force (Join-Path $hidden "node.exe") -ErrorAction SilentlyContinue

$exe = $hostExe -replace "\\", "\\"
$manifest = @"
{
  "name": "com.clipper.host",
  "description": "Starts Clipper when the extension saves or chooses a folder",
  "path": "$exe",
  "type": "stdio",
  "allowed_extensions": ["clipper@localhost"]
}
"@
Set-Content -Path (Join-Path $hostDir "firefox.json") -Value $manifest -Encoding ASCII
reg add "HKCU\Software\Mozilla\NativeMessagingHosts\com.clipper.host" /ve /d (Join-Path $hostDir "firefox.json") /f | Out-Null

$chromeManifest = @"
{
  "name": "com.clipper.host",
  "description": "Starts Clipper when the extension saves or chooses a folder",
  "path": "$exe",
  "type": "stdio",
  "allowed_origins": ["chrome-extension://kgekmmpoccjojaimikdjbamifdgdjfph/"]
}
"@
$chromePath = Join-Path $hostDir "chrome.json"
Set-Content -Path $chromePath -Value $chromeManifest -Encoding ASCII
reg add "HKCU\Software\Google\Chrome\NativeMessagingHosts\com.clipper.host" /ve /d $chromePath /f | Out-Null
reg add "HKCU\Software\Microsoft\Edge\NativeMessagingHosts\com.clipper.host" /ve /d $chromePath /f | Out-Null
$writer = Join-Path $root "scripts\browser_setup.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
  & py -3 $writer --write-host-bat
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
  & python $writer --write-host-bat
}
Write-Output "Native host built and registered."
