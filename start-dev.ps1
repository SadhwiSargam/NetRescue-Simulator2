# start-dev.ps1 - Launches NetRescue-Simulator Backend, Frontend, and Browser

$RootDir = $PSScriptRoot
if (-not $RootDir) { $RootDir = (Get-Location).Path }

# 1. Locate the Python virtual environment (.venv or venv)
$VenvActivate = $null
if (Test-Path "$RootDir\backend\.venv\Scripts\Activate.ps1") {
    $VenvActivate = "$RootDir\backend\.venv\Scripts\Activate.ps1"
} elseif (Test-Path "$RootDir\backend\venv\Scripts\Activate.ps1") {
    $VenvActivate = "$RootDir\backend\venv\Scripts\Activate.ps1"
}

# 2. Launch Backend Server in Window 1
$BackendCmd = if ($VenvActivate) {
    "Set-Location '$RootDir'; & '$VenvActivate'; python -m uvicorn backend.main:app --reload --port 9000"
} else {
    "Set-Location '$RootDir'; python -m uvicorn backend.main:app --reload --port 9000"
}
Start-Process powershell.exe -ArgumentList "-NoExit", "-Command", $BackendCmd

# 3. Launch Frontend Dev Server in Window 2
$FrontendCmd = "Set-Location '$RootDir'; `$env:PORT='4000'; `$env:BASE_PATH='/'; pnpm --filter @workspace/frontend run dev"
Start-Process powershell.exe -ArgumentList "-NoExit", "-Command", $FrontendCmd

# 4. Wait 4 seconds for servers to start, then open the browser
Write-Host "Starting backend (port 9000) and frontend (port 4000)..." -ForegroundColor Cyan
Start-Sleep -Seconds 4
Start-Process "http://localhost:4000"