# Stop Short Video Editor running without Docker (Windows)
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$pidFile = Join-Path $root ".run\backend.pid"
$python = Join-Path $root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $pidFile)) {
    Write-Host "Short Video Editor is not running."
    exit 0
}

$id = 0
$isNumber = [int]::TryParse((Get-Content $pidFile -Raw).Trim(), [ref]$id)
$process = if ($isNumber) { Get-Process -Id $id -ErrorAction SilentlyContinue } else { $null }

# Only stop the process if it really is this app's backend (the number may have been reused).
if ($process -and $process.Path -eq $python) {
    # /T also stops the child process Python starts on Windows.
    taskkill /PID $id /T /F 2>$null | Out-Null
    Write-Host "Short Video Editor has stopped. Your files in data/ are kept."
} else {
    Write-Host "Short Video Editor was not running."
}
Remove-Item $pidFile
