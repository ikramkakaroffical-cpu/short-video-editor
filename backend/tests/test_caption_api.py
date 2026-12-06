"""Integration tests: finding captions and making a video with them, through
the real app. Most use a pretend listener; the last one uses the real model."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import main
from app.caption_job import CaptionFinder
from app.captions import Word
from app.key_store import KeyStore
from app.uploads import UploadStore
from app.video_job import VideoMaker
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg

HEARD = [Word("Hello", 0.1, 0.5), Word("everyone.", 0.6, 1.1), Word("Welcome", 1.6, 2.0)]


def make_client(tmp_path, listener=None):
    app = main.create_app(
        key_store=KeyStore(tmp_path / "api_key.json"),
        upload_store=UploadStore(tmp_path / "uploads"),
        video_maker=VideoMaker(tmp_path / "outputs"),
        caption_finder=CaptionFinder(listener),
        frontend_dir=tmp_path / "no-frontend",
    )
    return TestClient(app)


def upload(client, path):
    with open(path, "rb") as f:
        response = client.post("/api/uploads", files={"file": (path.name, f)})
    assert response.status_code == 201
    return response.json()["id"]


def wait(client, address, busy=("preparing", "listening", "running"), seconds=120):
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get(address).json()
        if job["state"] not in busy:
            return job
        time.sleep(0.2)
    raise AssertionError(f"{address} took too long")


def test_nothing_found_yet(tmp_path):
    with make_client(tmp_path) as client:
        assert client.get("/api/captions").json()["state"] == "idle"


def test_find_captions(tmp_path, media):
    with make_client(tmp_path, lambda sound, progress: ("en", HEARD)) as client:
        clip = upload(client, media["speech_clip"])
        response = client.post("/api/captions", json={"clips": [clip], "transitions": []})
        assert response.status_code == 202
        job = wait(client, "/api/captions")
    assert job["state"] == "done"
    assert job["language"] == "en"
    assert [c["text"] for c in job["captions"]] == ["Hello everyone.", "Welcome"]
    # So the page can tell when the clips no longer match, even after a refresh:
    assert job["clips"] == [clip] and job["transitions"] == []


def test_the_listener_gets_the_joined_sound(tmp_path, media):
    received = {}

    def listener(sound, progress):
        received["exists"] = sound.is_file()
        received["size"] = sound.stat().st_size
        return "en", HEARD

    with make_client(tmp_path, listener) as client:
        ids = [upload(client, media["speech_clip"]), upload(client, media["picture"])]
        client.post("/api/captions", json={"clips": ids, "transitions": ["fade"]})
        wait(client, "/api/captions")
    assert received["exists"]
    assert received["size"] > 16000 * 2 * 8  # about 8.8 s of 16 kHz mono sound


def test_no_speech_gives_a_clear_message(tmp_path, media):
    with make_client(tmp_path, lambda sound, progress: (None, [])) as client:
        clip = upload(client, media["video"])
        client.post("/api/captions", json={"clips": [clip], "transitions": []})
        job = wait(client, "/api/captions")
    assert job["state"] == "no_speech"
    assert "couldn't hear any speech" in job["message"]
    assert job["captions"] == []


def test_a_failure_ends_with_a_plain_message(tmp_path, media):
    def broken(sound, progress):
        raise RuntimeError("model exploded")

    with make_client(tmp_path, broken) as client:
        clip = upload(client, media["video"])
        client.post("/api/captions", json={"clips": [clip], "transitions": []})
        job = wait(client, "/api/captions")
    assert job["state"] == "failed"
    assert "didn't work" in job["message"] or "couldn't be downloaded" in job["message"]
    assert "exploded" not in job["message"]


def test_busy_listening_blocks_a_second_start_and_deleting(tmp_path, media):
    release = threading.Event()

    def slow(sound, progress):
        progress(0.5)
        release.wait(10)
        return "en", HEARD

    with make_client(tmp_path, slow) as client:
        clip = upload(client, media["video"])
        plan = {"clips": [clip], "transitions": []}
        assert client.post("/api/captions", json=plan).status_code == 202
        assert client.post("/api/captions", json=plan).status_code == 409
        delete = client.delete(f"/api/uploads/{clip}")
        assert delete.status_code == 409
        assert "finding the words" in delete.json()["detail"]
        release.set()
        assert wait(client, "/api/captions")["state"] == "done"
        assert client.delete(f"/api/uploads/{clip}").status_code == 204


def test_bad_clip_list_is_refused(tmp_path):
    with make_client(tmp_path) as client:
        response = client.post("/api/captions", json={"clips": ["aaaaaaaaaaaa"], "transitions": []})
    assert response.status_code == 400


def test_make_a_video_with_corrected_captions(tmp_path, media):
    with make_client(tmp_path) as client:
        clip = upload(client, media["speech_clip"])
        plan = {
            "clips": [clip],
            "transitions": [],
            "captions": {
                "style": "clean",
                "lines": [
                    {"text": "Hello everyone.", "start": 0.0, "end": 1.4},
                    {"text": "Welcome to my", "start": 1.6, "end": 2.6},
                    {"text": "", "start": 2.6, "end": 3.3},  # the user emptied this one
                ],
            },
        }
        assert client.post("/api/video", json=plan).status_code == 202
        assert wait(client, "/api/video")["state"] == "done"


def test_bad_caption_style_is_refused(tmp_path, media):
    with make_client(tmp_path) as client:
        clip = upload(client, media["speech_clip"])
        plan = {"clips": [clip], "transitions": [],
                "captions": {"style": "comic", "lines": [{"text": "hi", "start": 0, "end": 1}]}}
        response = client.post("/api/video", json=plan)
    assert response.status_code == 400
    assert "Caption styles can only be" in response.json()["detail"]


@pytest.mark.live
def test_real_speech_clip_comes_back_with_correct_captions(tmp_path, media):
    """The ticket's 'done when': a clip with speech gets correct captions,
    and a clip with no speech gets a clear message."""
    with make_client(tmp_path) as client:  # the real faster-whisper listener
        speech = upload(client, media["speech_clip"])
        client.post("/api/captions", json={"clips": [speech], "transitions": []})
        job = wait(client, "/api/captions", seconds=600)
        assert job["state"] == "done", job
        text = " ".join(c["text"] for c in job["captions"]).lower()
        for expected in ("hello", "welcome", "channel", "beach"):
            assert expected in text

        silent = upload(client, media["tall_silent"])
        client.post("/api/captions", json={"clips": [silent], "transitions": []})
        job = wait(client, "/api/captions", seconds=600)
        assert job["state"] == "no_speech"
