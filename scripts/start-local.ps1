# Start Short Video Editor without Docker (Windows)
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$runDir = Join-Path $root ".run"
$pidFile = Join-Path $runDir "backend.pid"
$backend = Join-Path $root "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"
$errorLog = Join-Path $runDir "backend-errors.log"
Set-Location $root

# Returns the process if the saved process number belongs to this app's backend.
function Get-OurBackend {
    if (-not (Test-Path $pidFile)) { return $null }
    $id = 0
    if (-not [int]::TryParse((Get-Content $pidFile -Raw).Trim(), [ref]$id)) { return $null }
    $process = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($process -and $process.Path -eq $python) { return $process }
    return $null
}

foreach ($tool in "uv", "node", "npm", "ffmpeg") {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host "$tool is not installed. Please see the README for what to install."
        exit 1
    }
}

New-Item -ItemType Directory -Force data, $runDir | Out-Null

if (Get-OurBackend) {
    Write-Host "Short Video Editor is already running. Open http://localhost:8000"
    exit 0
}
Remove-Item $pidFile -ErrorAction SilentlyContinue  # left over from a crash or restart

if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host "Port 8000 is already in use by another program. Please close it and try again."
    exit 1
}

Write-Host "Building the page..."
Set-Location (Join-Path $root "frontend")
if (-not (Test-Path node_modules)) {
    npm ci
    if ($LASTEXITCODE -ne 0) { Write-Host "The page could not be built. See the messages above."; exit 1 }
}
npm run build
if ($LASTEXITCODE -ne 0) { Write-Host "The page could not be built. See the messages above."; exit 1 }

Write-Host "Preparing the backend..."
Set-Location $backend
uv sync
if ($LASTEXITCODE -ne 0) { Write-Host "The backend could not be installed. See the messages above."; exit 1 }
Set-Location $root

$process = Start-Process -FilePath $python `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $backend `
    -RedirectStandardOutput (Join-Path $runDir "backend.log") `
    -RedirectStandardError $errorLog `
    -WindowStyle Hidden -PassThru
$process.Id | Set-Content $pidFile

# Wait until the app answers, so we only say "running" when it really is.
for ($i = 0; $i -lt 30; $i++) {
    try {
        Invoke-RestMethod "http://127.0.0.1:8000/api/status" -TimeoutSec 2 | Out-Null
        Write-Host "Short Video Editor is running. Open http://localhost:8000"
        Write-Host "(Messages from the app are in .run\backend-errors.log)"
        exit 0
    } catch {
        if ($process.HasExited) { break }
        Start-Sleep -Seconds 1
    }
}

Write-Host "The app did not start. The last messages were:"
Get-Content $errorLog -Tail 15 -ErrorAction SilentlyContinue
taskkill /PID $process.Id /T /F 2>$null | Out-Null
Remove-Item $pidFile -ErrorAction SilentlyContinue
exit 1
