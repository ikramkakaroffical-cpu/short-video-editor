"""Checks that FFmpeg, which does all the video work, can be found and can do
everything the app needs.

FFmpeg comes with a helper called ffprobe, which reads a file's length and
contents. Both are needed. FFmpeg must also be able to draw text ("drawtext"),
which a few very small FFmpeg builds leave out.
"""

import shutil
import subprocess

# Shown on the page (via /api/status) and printed in the backend's log.
FFMPEG_MISSING_MESSAGE = (
    "FFmpeg was not found, or it can't draw text. The app needs it to edit videos. "
    "Please install the full FFmpeg (see the README), then restart the app."
)


def _can_draw_text() -> bool:
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(line.split()[1:2] == ["drawtext"] for line in result.stdout.splitlines())


def ffmpeg_available() -> bool:
    return (
        shutil.which("ffmpeg") is not None
        and shutil.which("ffprobe") is not None
        and _can_draw_text()
    )
