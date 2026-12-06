# Start Short Video Editor with Docker (Windows)
Set-Location (Join-Path $PSScriptRoot "..")
$name = "short-video-editor"

docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker is not running. Please start Docker Desktop and try again."
    exit 1
}

New-Item -ItemType Directory -Force data | Out-Null

Write-Host "Building the app (the first time takes a few minutes)..."
docker build -t $name .
if ($LASTEXITCODE -ne 0) { Write-Host "The build failed. See the messages above."; exit 1 }

docker rm -f $name 2>$null | Out-Null
docker run -d --name $name -p 127.0.0.1:8000:8000 -v "${PWD}\data:/app/data" $name | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Host "The app could not start. Is something else using port 8000?"; exit 1 }

Write-Host "Short Video Editor is running. Open http://localhost:8000"
