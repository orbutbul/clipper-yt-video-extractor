$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$hostDir = Join-Path $root "host"
$hidden = Join-Path $root "hidden-bin"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $csc)) {
  throw "csc.exe was not found. Install .NET Framework 4 developer tools."
}

New-Item -ItemType Directory -Path $hidden -Force | Out-Null
$hostExe = Join-Path $hostDir "clipper-host.exe"
$hiddenNode = Join-Path $hidden "node.exe"
& $csc /nologo /target:winexe "/out:$hostExe" (Join-Path $hostDir "host-launcher.cs")
if ($LASTEXITCODE -ne 0) { throw "clipper-host.exe failed to build." }
& $csc /nologo /target:winexe "/out:$hiddenNode" (Join-Path $hostDir "hidden-run.cs")
if ($LASTEXITCODE -ne 0) { throw "hidden node launcher failed to build." }
Copy-Item -Force (Join-Path $hidden "node.exe") (Join-Path $hidden "ffmpeg.exe")
Copy-Item -Force (Join-Path $hidden "node.exe") (Join-Path $hidden "ffprobe.exe")

$exe = (Join-Path $hostDir "clipper-host.exe") -replace "\\", "\\"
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
Write-Output "Native host built and registered."
