"""Shared test files: tiny real media made with FFmpeg once per test run."""

import shutil
import subprocess
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg is not installed",
)


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, timeout=120)


@pytest.fixture(scope="session")
def media(tmp_path_factory):
    """Paths to small test files: video (2 s), long_video (50 s), picture, music (2 s),
    sound_only_mp4 (an .mp4 with no picture), fake_video (text named .mp4) and
    video_as_picture (the 50 s video renamed .png)."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is not installed")
    folder = tmp_path_factory.mktemp("media")
    files = {
        "video": folder / "clip.mp4",
        "long_video": folder / "long.mp4",
        "picture": folder / "photo.png",
        "music": folder / "song.wav",
        "sound_only_mp4": folder / "voice.mp4",
        "fake_video": folder / "fake.mp4",
    }
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=160x120:rate=10", "-t", "2",
            "-pix_fmt", "yuv420p", str(files["video"]))
    _ffmpeg("-f", "lavfi", "-i", "color=c=blue:size=64x64:rate=1", "-t", "50",
            "-pix_fmt", "yuv420p", str(files["long_video"]))
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240", "-frames:v", "1", str(files["picture"]))
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", str(files["music"]))
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-c:a", "aac",
            str(files["sound_only_mp4"]))
    files["fake_video"].write_text("this is not a video")
    # A 50-second video renamed to look like a picture.
    files["video_as_picture"] = folder / "sneaky.png"
    shutil.copy(files["long_video"], files["video_as_picture"])
    # For joining: a wide clip with sound, and a tall clip without sound.
    files["wide_with_sound"] = folder / "wide.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=330", "-t", "2",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(files["wide_with_sound"]))
    # A plain black picture: text drawn on it is easy to find by colour.
    files["black_picture"] = folder / "black.png"
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:size=1080x1920", "-frames:v", "1",
            str(files["black_picture"]))
    # A video clip whose sound is a voice saying (made with Windows text-to-speech):
    # "Hello everyone. Welcome to my channel. Today we are going to the beach."
    files["speech_clip"] = folder / "speech.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=c=gray:size=160x284:rate=10",
            "-i", str(FIXTURES / "speech.wav"), "-shortest",
            "-pix_fmt", "yuv420p", "-c:a", "aac", str(files["speech_clip"]))
    files["tall_silent"] = folder / "tall.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=180x320:rate=24", "-t", "1.5",
            "-pix_fmt", "yuv420p", str(files["tall_silent"]))
    return files
