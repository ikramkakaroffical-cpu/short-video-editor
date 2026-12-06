"""Integration tests for uploading: real files, real ffprobe, the real app."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.key_store import KeyStore
from app.uploads import UploadStore
from app.video_job import VideoMaker
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


@pytest.fixture
def uploads(tmp_path):
    return UploadStore(tmp_path / "uploads")


def make_app(uploads, tmp_path):
    return main.create_app(
        key_store=KeyStore(tmp_path / "api_key.json"),
        upload_store=uploads,
        video_maker=VideoMaker(tmp_path / "outputs"),
        frontend_dir=tmp_path / "no-frontend",
    )


@pytest.fixture
def client(uploads, tmp_path):
    with TestClient(make_app(uploads, tmp_path)) as c:
        yield c


def send(client, path, name=None):
    with open(path, "rb") as f:
        return client.post("/api/uploads", files={"file": (name or path.name, f)})


def test_empty_list_includes_the_limits_for_the_page(client):
    listing = client.get("/api/uploads").json()
    assert listing["files"] == []
    assert listing["clip_seconds"] == 0
    assert listing["max_clip_seconds"] == 90.0
    assert listing["max_upload_bytes"] == 500 * 1024 * 1024
    assert ".mp4" in listing["accepted_extensions"]
    assert ".png" in listing["accepted_extensions"]
    assert ".mp3" in listing["accepted_extensions"]


def test_video_renamed_as_picture_cannot_dodge_the_length_limit(client, media):
    response = send(client, media["video_as_picture"])
    assert response.status_code == 400
    assert client.get("/api/uploads").json()["files"] == []


def test_huge_upload_is_refused_before_it_is_received(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 1000)
    # The size the browser announces is checked first; the body is never read.
    response = client.post(
        "/api/uploads",
        content=b"x" * 3_000_000,
        headers={"content-type": "multipart/form-data; boundary=abc"},
    )
    assert response.status_code == 413
    assert "too big" in response.json()["detail"]


def test_upload_a_video(client, media):
    response = send(client, media["video"], "Beach Day.mp4")
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Beach Day.mp4"
    assert body["kind"] == "video"
    assert body["seconds"] == pytest.approx(2.0, abs=0.2)
    assert body["size"] == media["video"].stat().st_size
    assert body["has_thumbnail"] is True


def test_uploaded_files_appear_in_the_list_with_total_length(client, media):
    send(client, media["video"])
    send(client, media["picture"])
    send(client, media["music"])
    listing = client.get("/api/uploads").json()
    assert [f["kind"] for f in listing["files"]] == ["video", "picture", "music"]
    assert listing["clip_seconds"] == pytest.approx(5.0, abs=0.2)  # music not counted


def test_thumbnail_is_served_as_a_jpeg(client, media):
    upload_id = send(client, media["picture"]).json()["id"]
    response = client.get(f"/api/uploads/{upload_id}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


def test_music_has_no_thumbnail(client, media):
    upload_id = send(client, media["music"]).json()["id"]
    assert client.get(f"/api/uploads/{upload_id}/thumbnail").status_code == 404


def test_unsupported_file_type_is_refused(client, tmp_path):
    notes = tmp_path / "notes.txt"
    notes.write_text("hello")
    response = send(client, notes)
    assert response.status_code == 400
    assert "isn't supported" in response.json()["detail"]
    assert client.get("/api/uploads").json()["files"] == []


def test_fake_video_is_refused_and_nothing_is_left_behind(client, media, uploads):
    response = send(client, media["fake_video"])
    assert response.status_code == 400
    assert "couldn't be read" in response.json()["detail"]
    assert list(uploads.folder.iterdir()) == []


def test_clips_over_the_length_limit_are_refused(client, media):
    assert send(client, media["long_video"], "one.mp4").status_code == 201  # 50 s
    response = send(client, media["long_video"], "two.mp4")  # would be 100 s
    assert response.status_code == 400
    assert "1:40" in response.json()["detail"]
    assert "1:30" in response.json()["detail"]
    assert len(client.get("/api/uploads").json()["files"]) == 1


def test_music_is_allowed_even_when_clips_are_at_the_limit(client, media, monkeypatch):
    monkeypatch.setattr(main, "MAX_CLIP_SECONDS", 2.5)
    assert send(client, media["video"]).status_code == 201  # 2 s of 2.5 s
    assert send(client, media["picture"]).status_code == 400  # +3 s: too long
    assert send(client, media["music"]).status_code == 201  # music doesn't count


def test_file_over_the_size_limit_is_refused(client, media, monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 100)
    response = send(client, media["video"])
    assert response.status_code == 413
    assert "too big" in response.json()["detail"]


def test_delete_an_upload(client, media):
    upload_id = send(client, media["video"]).json()["id"]
    assert client.delete(f"/api/uploads/{upload_id}").status_code == 204
    assert client.get("/api/uploads").json()["files"] == []
    assert client.delete(f"/api/uploads/{upload_id}").status_code == 404


def test_unsafe_ids_are_refused(client):
    for bad_id in ["..%2F..%2Fapi_key", "000000000000", "nope"]:
        assert client.delete(f"/api/uploads/{bad_id}").status_code == 404
        assert client.get(f"/api/uploads/{bad_id}/thumbnail").status_code == 404


def test_cut_off_uploads_are_cleaned_up_on_start(uploads, tmp_path):
    partial = uploads.new_temp_path()
    partial.write_bytes(b"half a video")
    with TestClient(make_app(uploads, tmp_path)):
        pass
    assert not partial.exists()
