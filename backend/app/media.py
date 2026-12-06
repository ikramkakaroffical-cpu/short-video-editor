"""Facts about media files: what kind they are, how long they are, and a
small preview picture. ffprobe reads the facts; FFmpeg makes the previews.
"""

import json
import re
import subprocess
from pathlib import Path

VIDEO_EXTENSIONS = [".mp4", ".mov", ".webm", ".mkv"]
PICTURE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]
MUSIC_EXTENSIONS = [".mp3", ".wav", ".m4a"]
ACCEPTED_EXTENSIONS = VIDEO_EXTENSIONS + PICTURE_EXTENSIONS + MUSIC_EXTENSIONS

# A picture becomes a clip of this length in the finished video.
PICTURE_SECONDS = 3.0

THUMBNAIL_WIDTH = 160

# How ffprobe names still-image formats. Used to check that a "picture" really
# is one, so a long video renamed to .png can't pass as a 3-second picture.
IMAGE_FORMATS = {"image2", "png_pipe", "jpeg_pipe", "webp_pipe", "jpegls_pipe"}


class MediaError(Exception):
    """The file is not a video, picture or music file we can use."""


def kind_for(filename: str) -> str | None:
    """'video', 'picture' or 'music' from the file's extension, or None."""
    extension = Path(filename).suffix.lower()
    if extension in VIDEO_EXTENSIONS:
        return "video"
    if extension in PICTURE_EXTENSIONS:
        return "picture"
    if extension in MUSIC_EXTENSIONS:
        return "music"
    return None


def _probe(path: Path) -> dict:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise MediaError("could not run ffprobe") from None
    if result.returncode != 0:
        raise MediaError("ffprobe could not read the file")
    return json.loads(result.stdout or "{}")


def _has_video_stream(streams: list[dict]) -> bool:
    # Album cover art inside a music file is an "attached picture", not video.
    return any(
        s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        for s in streams
    )


def _has_audio_stream(streams: list[dict]) -> bool:
    return any(s.get("codec_type") == "audio" for s in streams)


def _is_image_format(info: dict) -> bool:
    names = info.get("format", {}).get("format_name", "").split(",")
    return any(name in IMAGE_FORMATS for name in names)


def _to_seconds(value) -> float:
    """'12.5' or '00:01:02.5' -> seconds; anything unreadable -> 0."""
    if value is None:
        return 0.0
    text = str(value)
    match = re.fullmatch(r"(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if match:
        hours, minutes, seconds = match.groups()
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    try:
        return float(text)
    except ValueError:
        return 0.0


def _header_seconds(info: dict) -> float:
    """The length written inside the file. Some WEBM/MKV files keep it on each
    stream instead of on the whole file, so look in all those places."""
    candidates = [_to_seconds(info.get("format", {}).get("duration"))]
    for stream in info.get("streams", []):
        candidates.append(_to_seconds(stream.get("duration")))
        candidates.append(_to_seconds(stream.get("tags", {}).get("DURATION")))
    return max(candidates)


def _read_through_seconds(path: Path) -> float:
    """Last resort for files with no length written inside (e.g. videos recorded
    in a web browser): read the whole file quickly, without decoding it."""
    try:
        result = subprocess.run(
            # Copy every stream to "nowhere"; FFmpeg's progress lines ("time=...")
            # then tell us how far the file goes.
            ["ffmpeg", "-i", str(path), "-map", "0", "-c", "copy", "-f", "null", "-"],
            capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    times = re.findall(r"time=(\d+:\d+:\d+(?:\.\d+)?)", result.stderr)
    return _to_seconds(times[-1]) if times else 0.0


def media_seconds(path: Path, kind: str) -> float:
    """How long the file lasts in the video. Raises MediaError if unusable."""
    info = _probe(path)
    streams = info.get("streams", [])

    if kind == "picture":
        if not (_has_video_stream(streams) and _is_image_format(info)):
            raise MediaError("not a still picture")
        return PICTURE_SECONDS

    if kind == "video" and (not _has_video_stream(streams) or _is_image_format(info)):
        raise MediaError("no moving picture found")
    if kind == "music" and not _has_audio_stream(streams):
        raise MediaError("no sound found")

    seconds = _header_seconds(info) or _read_through_seconds(path)
    if seconds <= 0:
        raise MediaError("length could not be read")
    return seconds


def has_audio(path: Path) -> bool:
    """True if the file has a sound track."""
    try:
        return _has_audio_stream(_probe(path).get("streams", []))
    except MediaError:
        return False


def make_thumbnail(source: Path, target: Path, kind: str, seconds: float) -> bool:
    """Save a small JPEG preview. Returns False if it could not be made."""
    if kind == "music":
        return False
    command = ["ffmpeg", "-y", "-v", "error"]
    if kind == "video":
        command += ["-ss", f"{min(1.0, seconds / 2):.2f}"]  # a frame near the start
    command += ["-i", str(source), "-frames:v", "1",
                "-vf", f"scale={THUMBNAIL_WIDTH}:-2", str(target)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and target.is_file()
