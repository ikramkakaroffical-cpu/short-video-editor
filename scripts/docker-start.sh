#!/usr/bin/env bash
# Shared steps to start Short Video Editor with Docker on Mac and Linux.
# Run start-mac.sh or start-linux.sh rather than this file.
cd "$(dirname "$0")/.." || exit 1
NAME="short-video-editor"

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not running. Please start Docker and try again."
  echo "(On Linux you may also need sudo, or to add yourself to the docker group.)"
  exit 1
fi

mkdir -p data

echo "Building the app (the first time takes a few minutes)..."
docker build -t "$NAME" . || { echo "The build failed. See the messages above."; exit 1; }

docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" -p 127.0.0.1:8000:8000 -v "$PWD/data:/app/data" "$NAME" >/dev/null \
  || { echo "The app could not start. Is something else using port 8000?"; exit 1; }

echo "Short Video Editor is running. Open http://localhost:8000"
