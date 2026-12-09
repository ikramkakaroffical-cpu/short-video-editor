"""Integration tests: the real app, called the way the page calls it.

The check with Anthropic is replaced by a fake here; the real check is
tested in test_key_check.py.
"""

import pytest
from fastapi.testclient import TestClient

from app import key_check, main
from app.key_check import KeyCheckError
from app.key_store import KeyStore
from app.uploads import UploadStore
from app.video_job import VideoMaker

SECRET = "sk-ant-api03-very-secret-value-a1B2"


@pytest.fixture
def store(tmp_path):
    return KeyStore(tmp_path / "data" / "api_key.json")


@pytest.fixture
def frontend_dir(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "index.html").write_text("<html>Short Video Editor page</html>")
    return out


@pytest.fixture
def uploads(tmp_path):
    return UploadStore(tmp_path / "data" / "uploads")


@pytest.fixture
def make_client(store, uploads, frontend_dir, monkeypatch):
    """Build a test client; ffmpeg=False pretends FFmpeg is not installed."""
    monkeypatch.setattr(key_check, "check_key", lambda key: None)

    def build(ffmpeg=True, frontend=frontend_dir):
        monkeypatch.setattr(main, "ffmpeg_available", lambda: ffmpeg)
        app = main.create_app(
            key_store=store,
            upload_store=uploads,
            video_maker=VideoMaker(uploads.folder.parent / "outputs"),
            frontend_dir=frontend,
        )
        return TestClient(app)

    return build


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def reject(message, status):
    def fake_check(key):
        raise KeyCheckError(message, status)

    return fake_check


def test_status_with_no_key(client):
    assert client.get("/api/status").json() == {
        "ffmpeg_found": True,
        "ffmpeg_message": None,
        "has_key": False,
        "key_hint": None,
    }


def test_saving_a_good_key_stores_it_and_shows_only_a_hint(client, store):
    response = client.post("/api/key", json={"key": SECRET})
    assert response.status_code == 200
    assert response.json()["has_key"] is True
    assert response.json()["key_hint"] == "…a1B2"
    assert store.load() == SECRET


def test_saved_key_is_remembered_by_status(client):
    client.post("/api/key", json={"key": SECRET})
    assert client.get("/api/status").json()["has_key"] is True


def test_key_is_trimmed_before_saving(client, store):
    client.post("/api/key", json={"key": f"  {SECRET}\n"})
    assert store.load() == SECRET


def test_empty_key_is_refused(client, store):
    response = client.post("/api/key", json={"key": "   "})
    assert response.status_code == 400
    assert response.json()["detail"] == "Please paste your Claude API key."
    assert store.load() is None


@pytest.mark.parametrize(
    "bad_key",
    ["sk-ant-api03-abc\ndef", "sk-ant api03 abc", "sk-ant-api03-abc\tdef", "sk-ant-ключ"],
)
def test_key_with_spaces_line_breaks_or_odd_characters_is_refused(client, store, bad_key):
    response = client.post("/api/key", json={"key": bad_key})
    assert response.status_code == 400
    assert "no spaces or line breaks" in response.json()["detail"]
    assert store.load() is None


def test_rejected_key_is_not_saved(client, store, monkeypatch):
    monkeypatch.setattr(key_check, "check_key", reject("This key was not accepted.", 400))
    response = client.post("/api/key", json={"key": SECRET})
    assert response.status_code == 400
    assert response.json()["detail"] == "This key was not accepted."
    assert store.load() is None


def test_no_internet_gives_a_clear_message(client, store, monkeypatch):
    monkeypatch.setattr(key_check, "check_key", reject("Could not reach Anthropic.", 502))
    response = client.post("/api/key", json={"key": SECRET})
    assert response.status_code == 502
    assert response.json()["detail"] == "Could not reach Anthropic."
    assert store.load() is None


def test_rejected_key_keeps_the_old_saved_key(client, store, monkeypatch):
    store.save("old-working-key")
    monkeypatch.setattr(key_check, "check_key", reject("This key was not accepted.", 400))
    client.post("/api/key", json={"key": SECRET})
    assert store.load() == "old-working-key"


def test_full_key_never_appears_in_any_response(client):
    responses = [
        client.post("/api/key", json={"key": SECRET}),
        client.get("/api/status"),
    ]
    for response in responses:
        assert SECRET not in response.text


def test_delete_removes_the_key(client, store):
    client.post("/api/key", json={"key": SECRET})
    response = client.delete("/api/key")
    assert response.status_code == 204
    assert store.load() is None
    assert client.get("/api/status").json()["has_key"] is False


def test_missing_ffmpeg_is_reported_with_a_clear_message(make_client):
    with make_client(ffmpeg=False) as c:
        status = c.get("/api/status").json()
    assert status["ffmpeg_found"] is False
    assert "Please install the full FFmpeg" in status["ffmpeg_message"]


def test_page_is_served_at_the_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Short Video Editor page" in response.text


def test_clear_message_when_page_not_built(make_client, tmp_path):
    with make_client(frontend=tmp_path / "missing") as c:
        response = c.get("/")
    assert response.status_code == 200
    assert "not been built" in response.text



# ----- The page's version (so an open page can tell the app was updated) -----


def test_every_answer_says_which_build_of_the_page_belongs_to_it(tmp_path):
    from app.main import app_version
    from tests.conftest import make_test_app
    page = tmp_path / "page"
    chunks = page / "_next" / "static" / "chunks"
    chunks.mkdir(parents=True)
    (chunks / "main-1a2b.js").write_text("code")
    (page / "index.html").write_text("<html>build id abc</html>")
    first = app_version(page)
    with make_test_app(tmp_path, frontend_dir=page) as client:
        assert client.get("/api/status").headers["X-App-Version"] == first
        assert client.get("/api/uploads").headers["X-App-Version"] == first
    # Rebuilt from the same code: only the build id in index.html changes.
    (page / "index.html").write_text("<html>build id xyz</html>")
    assert app_version(page) == first
    # New code: new file names.
    (chunks / "main-1a2b.js").rename(chunks / "main-9f8e.js")
    assert app_version(page) != first
    assert app_version(tmp_path / "missing") == "dev"
