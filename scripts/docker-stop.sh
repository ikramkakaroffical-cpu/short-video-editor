#!/usr/bin/env bash
# Shared steps to stop Short Video Editor running in Docker on Mac and Linux.
# Run stop-mac.sh or stop-linux.sh rather than this file.
docker rm -f short-video-editor >/dev/null 2>&1
echo "Short Video Editor has stopped. Your files in data/ are kept."
