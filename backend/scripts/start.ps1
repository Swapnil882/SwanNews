# SwanNews Backend Launcher (Windows PowerShell)
# Reads HOST and PORT from backend/.env (with safe defaults) and starts uvicorn.

$ErrorActionPreference = "Stop"
$BackendDir = Split-Path -Parent $PSScriptRoot
Set-Location $BackendDir

$HostAddr = "127.0.0.1"
$Port = "8000"

$EnvFile = Join-Path $BackendDir ".env"
if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { return }
        $parts = $line.Split("=", 2)
        $key = $parts[0].Trim()
        $val = $parts[1].Trim().Trim('"').Trim("'")
        if ($key -eq "HOST" -and $val) { $HostAddr = $val }
        if ($key -eq "PORT" -and $val) { $Port = $val }
    }
}

Write-Host "Starting SwanNews API on http://${HostAddr}:${Port} (docs: /docs)..." -ForegroundColor Cyan
python -m uvicorn app.main:app --host $HostAddr --port $Port --reload
