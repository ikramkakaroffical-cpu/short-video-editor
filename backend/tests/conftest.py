"""Shared test helpers: tiny real media made with FFmpeg once per test run, and
helpers to run the real app in tests without touching the real data/ folder."""

import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import clip_watcher, main
from app.captions import Word
from app.clip_summary import AiMoment, AiSummary
from app.clip_watcher import ClipWatcher
from app.key_store import KeyStore
from app.uploads import UploadStore
from app.video_job import VideoMaker

FIXTURES = Path(__file__).parent / "fixtures"

# Job states that mean "still working" (video and caption jobs).
BUSY_STATES = ("running", "preparing", "listening")


class PretendSummarizer:
    """A pretend Claude for looking at clips: describes what it was given and
    remembers each call."""

    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls = []

    def __call__(self, key, frames, speech, kind, seconds):
        self.calls.append(dict(key=key, frames=frames, speech=speech, kind=kind, seconds=seconds))
        if self.error:
            raise self.error
        return AiSummary(
            overview=f"A {kind} with {len(frames)} pictures.",
            moments=[AiMoment(start=0, end=None, what="something happens", where=None)],
        )


def pretend_listener(sound, on_progress):
    """A pretend speech model: always hears the same two words."""
    on_progress(1.0)
    return "en", [Word("Hello", 0.2, 0.5), Word("there.", 0.6, 0.9)]


@pytest.fixture(autouse=True)
def no_real_claude_for_clips(request, monkeypatch):
    """Outside live tests, looking at clips can never reach the real Claude or
    the real speech model, even in an app made without make_test_app."""
    if request.node.get_closest_marker("live"):
        return

    def blocked(*args, **kwargs):
        raise RuntimeError("a test tried to use the real Claude or speech model")

    monkeypatch.setattr(clip_watcher, "ask_claude_to_summarize", blocked)
    monkeypatch.setattr(clip_watcher, "listen_on_pc", blocked)


def make_test_app(tmp_path: Path, **parts) -> TestClient:
    """The real app, with every store and job in tmp_path. Pass e.g.
    video_maker=... or caption_finder=... to use your own. Use it in a `with`.
    Clips are looked at with a pretend Claude and speech model unless you pass
    your own clip_watcher."""
    parts.setdefault("key_store", KeyStore(tmp_path / "api_key.json"))
    parts.setdefault("upload_store", UploadStore(tmp_path / "uploads"))
    parts.setdefault("clip_watcher", ClipWatcher(
        parts["upload_store"], parts["key_store"],
        summarizer=PretendSummarizer(), listener=pretend_listener,
    ))
    parts.setdefault("video_maker", VideoMaker(tmp_path / "outputs"))
    parts.setdefault("frontend_dir", tmp_path / "no-frontend")
    return TestClient(main.create_app(**parts))


def upload(client: TestClient, path: Path, name: str | None = None) -> str:
    """Upload a file through the API and return its id (the upload must succeed)."""
    with open(path, "rb") as f:
        response = client.post("/api/uploads", files={"file": (name or path.name, f)})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def wait_until_seen(watcher: ClipWatcher, seconds: float = 60) -> None:
    """Wait until the watcher has looked at every clip in its line."""
    deadline = time.time() + seconds
    while not watcher.is_idle():
        if time.time() > deadline:
            raise AssertionError("looking at the clips took too long")
        time.sleep(0.05)


def wait_for(client: TestClient, address: str, seconds: float = 120) -> dict:
    """Ask `address` (/api/video or /api/captions) until the job stops working."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get(address).json()
        if job["state"] not in BUSY_STATES:
            return job
        time.sleep(0.2)
    raise AssertionError(f"{address} took too long")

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
    # Background music: a 1.5 s tone at 1500 Hz (a different pitch from the
    # clips' 330 Hz "voice", so the music can be measured on its own).
    files["music_tone"] = folder / "music.wav"
    _ffmpeg("-f", "lavfi", "-i", "sine=frequency=1500", "-t", "1.5", str(files["music_tone"]))
    files["tall_silent"] = folder / "tall.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=size=180x320:rate=24", "-t", "1.5",
            "-pix_fmt", "yuv420p", str(files["tall_silent"]))
    return files
