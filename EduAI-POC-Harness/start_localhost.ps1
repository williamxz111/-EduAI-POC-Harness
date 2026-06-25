$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Start-Process -FilePath "cmd.exe" -ArgumentList @("/k", "start_localhost.cmd") -WorkingDirectory $Root
Start-Sleep -Seconds 4
Start-Process "http://localhost:8054"
