#!/usr/bin/env bash
# Stop Short Video Editor running without Docker (Mac and Linux)
cd "$(dirname "$0")/.." || exit 1
PID_FILE=".run/backend.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "Short Video Editor is not running."
  exit 0
fi

PID="$(cat "$PID_FILE")"
# Only stop the process if it really is this app's backend (the number may have been reused).
if ps -p "$PID" -o command= 2>/dev/null | grep -q "uvicorn app.main:app"; then
  kill "$PID"
  echo "Short Video Editor has stopped. Your files in data/ are kept."
else
  echo "Short Video Editor was not running."
fi
rm -f "$PID_FILE"
