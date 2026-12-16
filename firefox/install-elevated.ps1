$dest = "C:\Program Files\Mozilla Firefox"
Copy-Item -Force "$PSScriptRoot\clipper-autoconfig.js" "$dest\defaults\pref\clipper-autoconfig.js"
Copy-Item -Force "$PSScriptRoot\clipper.cfg" "$dest\clipper.cfg"
Set-Content -Path "$PSScriptRoot\..\host\install-ok.txt" -Value "ok"
