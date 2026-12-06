#!/usr/bin/env bash
# Start Short Video Editor without Docker (Mac and Linux)
cd "$(dirname "$0")/.." || exit 1
PID_FILE=".run/backend.pid"
URL="http://127.0.0.1:8000/api/status"

# True if the saved process number belongs to this app's backend (not a reused number).
our_backend_running() {
  [ -f "$PID_FILE" ] || return 1
  ps -p "$(cat "$PID_FILE")" -o command= 2>/dev/null | grep -q "uvicorn app.main:app"
}

for tool in uv node npm ffmpeg curl; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "$tool is not installed. Please see the README for what to install."
    exit 1
  fi
done

mkdir -p data .run

if our_backend_running; then
  echo "Short Video Editor is already running. Open http://localhost:8000"
  exit 0
fi
rm -f "$PID_FILE"  # left over from a crash or restart

if curl -s -o /dev/null http://127.0.0.1:8000/; then
  echo "Port 8000 is already in use by another program. Please close it and try again."
  exit 1
fi

echo "Building the page..."
(
  cd frontend || exit 1
  [ -d node_modules ] || npm ci || exit 1
  npm run build || exit 1
) || { echo "The page could not be built. See the messages above."; exit 1; }

echo "Preparing the backend..."
(cd backend && uv sync) || { echo "The backend could not be installed. See the messages above."; exit 1; }

(cd backend && exec nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000) \
  > .run/backend.log 2>&1 &
echo $! > "$PID_FILE"

# Wait until the app answers, so we only say "running" when it really is.
for _ in $(seq 1 30); do
  if curl -s -o /dev/null "$URL"; then
    echo "Short Video Editor is running. Open http://localhost:8000"
    echo "(Messages from the app are in .run/backend.log)"
    exit 0
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then break; fi
  sleep 1
done

echo "The app did not start. The last messages were:"
tail -n 15 .run/backend.log
kill "$(cat "$PID_FILE")" 2>/dev/null
rm -f "$PID_FILE"
exit 1
