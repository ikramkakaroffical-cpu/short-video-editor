# Stop Short Video Editor running in Docker (Windows)
$name = "short-video-editor"

docker rm -f $name 2>$null | Out-Null
Write-Host "Short Video Editor has stopped. Your files in data/ are kept."
