"""Checks that FFmpeg, which does all the video work, can be found.

FFmpeg comes with a helper called ffprobe, which reads a file's length and
contents. Both are needed.
"""

import shutil

# Shown on the page (via /api/status) and printed in the backend's log.
FFMPEG_MISSING_MESSAGE = (
    "FFmpeg was not found. The app needs it to edit videos. "
    "Please install FFmpeg (see the README), then restart the app."
)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
