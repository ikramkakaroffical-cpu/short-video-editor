"""Integration tests: ordering clips and making a video through the real app."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import main, video_job
from app.key_store import KeyStore
from app.render import RenderError
from app.uploads import UploadStore
from app.video_job import VideoMaker
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


@pytest.fixture
def maker(tmp_path):
    return VideoMaker(tmp_path / "outputs")


@pytest.fixture
def client(tmp_path, maker):
    app = main.create_app(
        key_store=KeyStore(tmp_path / "api_key.json"),
        upload_store=UploadStore(tmp_path / "uploads"),
        video_maker=maker,
        frontend_dir=tmp_path / "no-frontend",
    )
    with TestClient(app) as c:
        yield c


def upload(client, path, name=None):
    with open(path, "rb") as f:
        response = client.post("/api/uploads", files={"file": (name or path.name, f)})
    assert response.status_code == 201
    return response.json()["id"]


def wait_until_finished(client, seconds=60):
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get("/api/video").json()
        if job["state"] != "running":
            return job
        time.sleep(0.2)
    raise AssertionError("the video took too long")


# --- order ---

def test_list_offers_the_transitions(client):
    assert client.get("/api/uploads").json()["transitions"] == [
        "none", "fade", "dissolve", "slideleft", "wipeleft",
    ]


def test_new_order_is_saved_and_kept(client, media):
    first = upload(client, media["video"])
    second = upload(client, media["picture"])
    response = client.put("/api/uploads/order", json={"ids": [second, first]})
    assert response.status_code == 200
    assert [f["id"] for f in response.json()["files"]] == [second, first]
    assert [f["id"] for f in client.get("/api/uploads").json()["files"]] == [second, first]


def test_order_that_misses_or_invents_files_is_refused(client, media):
    first = upload(client, media["video"])
    upload(client, media["picture"])
    for ids in ([first], [first, "aaaaaaaaaaaa"], [first, first]):
        assert client.put("/api/uploads/order", json={"ids": ids}).status_code == 400


# --- making a video ---

def test_make_a_video_and_download_it(client, media):
    clip = upload(client, media["wide_with_sound"])
    picture = upload(client, media["picture"])
    assert client.get("/api/video").json()["state"] == "idle"

    response = client.post("/api/video", json={"clips": [clip, picture], "transitions": ["fade"]})
    assert response.status_code == 202
    assert response.json()["state"] in ("running", "done")

    job = wait_until_finished(client)
    assert job["state"] == "done"
    assert job["progress"] == 1.0
    video = client.get(f"/api/videos/{job['video']}")
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4"
    assert len(video.content) > 1000


@pytest.mark.parametrize(
    "plan, message",
    [
        ({"clips": [], "transitions": []}, "at least one"),
        ({"clips": ["CLIP", "CLIP"], "transitions": []}, "one transition"),
        ({"clips": ["CLIP", "CLIP"], "transitions": ["spin"]}, "Transitions can only be"),
        ({"clips": ["aaaaaaaaaaaa"], "transitions": []}, "not found"),
        ({"clips": ["SONG"], "transitions": []}, "not found"),
    ],
)
def test_bad_plans_are_refused(client, media, plan, message):
    ids = {"CLIP": upload(client, media["video"]), "SONG": upload(client, media["music"])}
    plan["clips"] = [ids.get(c, c) for c in plan["clips"]]
    response = client.post("/api/video", json=plan)
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_only_one_video_at_a_time_and_no_deleting_meanwhile(client, media, monkeypatch):
    release = threading.Event()

    def slow_render(clips, transitions, output, on_progress, **kwargs):
        release.wait(10)
        output.write_bytes(b"pretend video")

    monkeypatch.setattr(video_job, "render", slow_render)
    clip = upload(client, media["video"])
    plan = {"clips": [clip], "transitions": []}
    assert client.post("/api/video", json=plan).status_code == 202
    assert client.post("/api/video", json=plan).status_code == 409
    assert client.delete(f"/api/uploads/{clip}").status_code == 409

    release.set()
    assert wait_until_finished(client)["state"] == "done"
    assert client.delete(f"/api/uploads/{clip}").status_code == 204


@pytest.mark.parametrize("problem", [RenderError("ffmpeg exploded"), TypeError("surprise")])
def test_any_failure_ends_the_job_with_a_plain_message(client, media, monkeypatch, maker, problem):
    """Even an unexpected error must not leave the job stuck on 'running'."""

    def broken_render(clips, transitions, output, on_progress, **kwargs):
        output.write_bytes(b"half")
        raise problem

    monkeypatch.setattr(video_job, "render", broken_render)
    clip = upload(client, media["video"])
    client.post("/api/video", json={"clips": [clip], "transitions": []})
    job = wait_until_finished(client)
    assert job["state"] == "failed"
    assert "couldn't be made" in job["message"]
    assert str(problem) not in job["message"]
    assert list(maker.folder.glob("*.part")) == []  # half-made file removed
    assert client.delete(f"/api/uploads/{clip}").status_code == 204  # not stuck


def test_video_is_named_after_the_users_clock(client, media):
    clip = upload(client, media["video"])
    plan = {"clips": [clip], "transitions": [], "local_time": "20261206-153012"}
    client.post("/api/video", json=plan)
    assert wait_until_finished(client)["video"] == "video-20261206-153012.mp4"


def test_odd_clock_values_are_ignored(client, media):
    clip = upload(client, media["video"])
    plan = {"clips": [clip], "transitions": [], "local_time": "../../evil"}
    client.post("/api/video", json=plan)
    name = wait_until_finished(client)["video"]
    assert name.startswith("video-") and "evil" not in name


def test_clip_that_vanishes_at_the_last_moment_gives_a_clear_message(client, media, monkeypatch):
    clip = upload(client, media["video"])
    monkeypatch.setattr(UploadStore, "media_path", lambda self, upload_id: None)
    response = client.post("/api/video", json={"clips": [clip], "transitions": []})
    assert response.status_code == 400
    assert "refresh the page" in response.json()["detail"]


def test_list_offers_text_styles_and_limits(client):
    listing = client.get("/api/uploads").json()
    assert listing["text_styles"] == ["bold", "clean", "highlight"]
    assert listing["max_text_chars"] == 80
    assert listing["max_text_items"] == 10


def test_make_a_video_with_text(client, media):
    clip = upload(client, media["picture"])
    plan = {
        "clips": [clip],
        "transitions": [],
        "texts": [
            {"text": "Hello: 100%", "style": "bold", "start": 0, "end": 2},
            {"text": "Follow for more", "style": "highlight", "start": 1},
        ],
    }
    assert client.post("/api/video", json=plan).status_code == 202
    assert wait_until_finished(client)["state"] == "done"


@pytest.mark.parametrize(
    "text, message",
    [
        ({"text": "", "style": "bold"}, "empty"),
        ({"text": "Hi", "style": "comic"}, "styles can only be"),
        ({"text": "Hi", "style": "bold", "start": 30}, "starts after the video ends"),
    ],
)
def test_bad_text_is_refused_before_starting(client, media, text, message):
    clip = upload(client, media["picture"])  # a 3-second video
    response = client.post("/api/video", json={"clips": [clip], "transitions": [], "texts": [text]})
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert client.get("/api/video").json()["state"] == "idle"


def test_unsafe_video_names_are_refused(client):
    for name in ["..%2Fapi_key.json", "video.mp4", "video-20260101-120000.mp4"]:
        assert client.get(f"/api/videos/{name}").status_code == 404


def test_half_made_videos_are_cleaned_up_on_start(tmp_path, maker):
    maker.folder.mkdir(parents=True)
    partial = maker.folder / "video-20260101-120000.mp4.part"
    partial.write_bytes(b"half")
    app = main.create_app(
        key_store=KeyStore(tmp_path / "k.json"),
        upload_store=UploadStore(tmp_path / "uploads"),
        video_maker=maker,
        frontend_dir=tmp_path / "x",
    )
    with TestClient(app):
        pass
    assert not partial.exists()
