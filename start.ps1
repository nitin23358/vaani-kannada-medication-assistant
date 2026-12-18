# One-click start: builds the UI if needed, starts the API + UI on one port, opens the browser.
# Usage (from the project folder):  powershell -ExecutionPolicy Bypass -File .\start.ps1 [-Port 8000]
param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Python environment not found at $python. Create it and install backend\requirements.txt first." }

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host "Port $Port is already in use by process $($busy[0].OwningProcess)." -ForegroundColor Yellow
    Write-Host "Stop it (Stop-Process -Id $($busy[0].OwningProcess)) or run: .\start.ps1 -Port 8001"
    exit 1
}

$dist = Join-Path $root "frontend\dist\index.html"
if (-not (Test-Path $dist)) {
    Write-Host "Building the web interface (first run only)..."
    Push-Location (Join-Path $root "frontend")
    try {
        if (-not (Test-Path "node_modules")) { npm.cmd install }
        npm.cmd run build
    } finally { Pop-Location }
}

# Optional Indic Parler-TTS voice worker (separate environment on D:), from local.env.
$envFile = Join-Path $root "local.env"
$settings = @{}
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^\s*([A-Z0-9_]+)\s*=\s*(.*)$') { $settings[$Matches[1]] = $Matches[2].Trim() }
    }
}
$parler = $null
if ($settings["PARLER_PYTHON"] -and $settings["PARLER_MODEL_DIR"] -and (Test-Path $settings["PARLER_PYTHON"]) -and (Test-Path $settings["PARLER_MODEL_DIR"])) {
    $workerPort = ([uri]$settings["PARLER_WORKER_URL"]).Port
    if (-not (Get-NetTCPConnection -LocalPort $workerPort -State Listen -ErrorAction SilentlyContinue)) {
        Write-Host "Starting the Indic Parler-TTS voice worker on port $workerPort (loads in ~1-2 min)..."
        $parler = Start-Process -FilePath $settings["PARLER_PYTHON"] -WindowStyle Minimized -PassThru `
            -ArgumentList @((Join-Path $root "backend\tools\parler_worker.py"), "--model", $settings["PARLER_MODEL_DIR"], "--port", $workerPort)
    }
}

Write-Host "Starting on http://127.0.0.1:$Port  (Ctrl+C to stop). The Kannada voice loads in the background (~30 s)."
Start-Job -ScriptBlock { param($u) Start-Sleep 4; Start-Process $u } -ArgumentList "http://127.0.0.1:$Port" | Out-Null
Push-Location (Join-Path $root "backend")
try { & $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port }
finally {
    Pop-Location
    if ($parler -and -not $parler.HasExited) { Stop-Process -Id $parler.Id }
}
