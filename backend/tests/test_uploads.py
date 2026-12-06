import json
import shutil

import pytest

from app.uploads import UploadStore
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def add_file(store: UploadStore, source, name, kind, seconds):
    temp = store.new_temp_path()
    shutil.copy(source, temp)
    return store.add(temp, name, kind, seconds)


@pytest.fixture
def store(tmp_path):
    return UploadStore(tmp_path / "uploads")


def test_empty_store_lists_nothing(store):
    assert store.list() == []
    assert store.clip_seconds() == 0


def test_added_file_is_listed_with_its_details(store, media):
    upload = add_file(store, media["video"], "My Holiday.mp4", "video", 2.0)
    assert upload.name == "My Holiday.mp4"
    assert upload.kind == "video"
    assert upload.size == media["video"].stat().st_size
    assert upload.has_thumbnail is True
    assert store.list() == [upload]


def test_files_are_listed_oldest_first(store, media):
    first = add_file(store, media["video"], "first.mp4", "video", 2.0)
    second = add_file(store, media["picture"], "second.png", "picture", 3.0)
    assert [u.id for u in store.list()] == [first.id, second.id]


def test_uploads_survive_a_restart(store, media):
    upload = add_file(store, media["video"], "clip.mp4", "video", 2.0)
    assert UploadStore(store.folder).list() == [upload]


def test_music_does_not_count_towards_clip_length(store, media):
    add_file(store, media["video"], "clip.mp4", "video", 2.0)
    add_file(store, media["picture"], "photo.png", "picture", 3.0)
    add_file(store, media["music"], "song.wav", "music", 2.0)
    assert store.clip_seconds() == pytest.approx(5.0)


def test_music_has_no_thumbnail(store, media):
    assert add_file(store, media["music"], "song.wav", "music", 2.0).has_thumbnail is False


def test_delete_removes_all_three_files(store, media):
    upload = add_file(store, media["video"], "clip.mp4", "video", 2.0)
    assert store.delete(upload.id) is True
    assert store.list() == []
    assert list(store.folder.iterdir()) == []


def test_delete_unknown_or_unsafe_id_does_nothing(store, media):
    add_file(store, media["video"], "clip.mp4", "video", 2.0)
    for bad_id in ["000000000000", "../../etc", "ABC", ""]:
        assert store.delete(bad_id) is False
    assert len(store.list()) == 1


def test_original_name_is_never_used_as_a_path(store, media):
    upload = add_file(store, media["video"], "../../evil.mp4", "video", 2.0)
    assert upload.name == "evil.mp4"
    assert (store.folder / f"{upload.id}.mp4").is_file()


def test_broken_details_file_is_skipped(store, media):
    add_file(store, media["video"], "clip.mp4", "video", 2.0)
    (store.folder / "aaaaaaaaaaaa.json").write_text("not json")
    assert len(store.list()) == 1


def test_details_pointing_outside_the_folder_are_ignored(store, media):
    upload = add_file(store, media["video"], "clip.mp4", "video", 2.0)
    details_path = store.folder / f"{upload.id}.json"
    details = json.loads(details_path.read_text())
    details["file"] = "../outside.mp4"
    details_path.write_text(json.dumps(details))
    assert store.list() == []
    assert store.delete(upload.id) is False


def test_a_save_that_fails_halfway_leaves_nothing_behind(store, media, monkeypatch):
    def broken_thumbnail(*args):
        raise OSError("disk full")

    monkeypatch.setattr("app.uploads.make_thumbnail", broken_thumbnail)
    with pytest.raises(OSError):
        add_file(store, media["video"], "clip.mp4", "video", 2.0)
    assert list(store.folder.iterdir()) == []


def test_receive_writes_the_incoming_data(store):
    import io

    temp = store.receive(io.BytesIO(b"some video bytes"))
    assert temp.suffix == ".part"
    assert temp.read_bytes() == b"some video bytes"


def test_chosen_order_is_kept_and_survives_a_restart(store, media):
    a = add_file(store, media["video"], "a.mp4", "video", 2.0)
    b = add_file(store, media["picture"], "b.png", "picture", 3.0)
    c = add_file(store, media["music"], "c.wav", "music", 2.0)
    store.set_order([c.id, b.id, a.id])
    assert [u.id for u in UploadStore(store.folder).list()] == [c.id, b.id, a.id]


def test_new_uploads_go_after_the_chosen_order(store, media):
    a = add_file(store, media["video"], "a.mp4", "video", 2.0)
    b = add_file(store, media["picture"], "b.png", "picture", 3.0)
    store.set_order([b.id, a.id])
    c = add_file(store, media["music"], "c.wav", "music", 2.0)
    assert [u.id for u in store.list()] == [b.id, a.id, c.id]


def test_order_must_name_every_file_once(store, media):
    a = add_file(store, media["video"], "a.mp4", "video", 2.0)
    add_file(store, media["picture"], "b.png", "picture", 3.0)
    for ids in ([a.id], [a.id, a.id], [a.id, "aaaaaaaaaaaa"]):
        with pytest.raises(ValueError):
            store.set_order(ids)


def test_damaged_order_file_falls_back_to_upload_order(store, media):
    a = add_file(store, media["video"], "a.mp4", "video", 2.0)
    b = add_file(store, media["picture"], "b.png", "picture", 3.0)
    (store.folder / "order.txt").write_bytes(b"\xff\xfe garbage")
    assert [u.id for u in store.list()] == [a.id, b.id]


def test_media_path_only_for_real_uploads(store, media):
    a = add_file(store, media["video"], "a.mp4", "video", 2.0)
    assert store.media_path(a.id) == store.folder / f"{a.id}.mp4"
    assert store.media_path("aaaaaaaaaaaa") is None
    assert store.media_path("../secret") is None


def test_partial_uploads_are_cleaned_up(store):
    partial = store.new_temp_path()
    partial.write_bytes(b"half a video")
    store.remove_partial_files()
    assert not partial.exists()
