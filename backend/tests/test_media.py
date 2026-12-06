import pytest

from app import media as media_module
from app.media import PICTURE_SECONDS, MediaError, kind_for, make_thumbnail, media_seconds
from tests.conftest import needs_ffmpeg


@pytest.mark.parametrize(
    "name, kind",
    [
        ("clip.mp4", "video"), ("CLIP.MOV", "video"), ("a.webm", "video"), ("a.mkv", "video"),
        ("photo.jpg", "picture"), ("photo.JPEG", "picture"), ("a.png", "picture"),
        ("a.webp", "picture"), ("song.mp3", "music"), ("a.wav", "music"), ("a.m4a", "music"),
        ("notes.txt", None), ("noextension", None), ("movie.avi", None),
    ],
)
def test_kind_for_uses_the_extension(name, kind):
    assert kind_for(name) == kind


@needs_ffmpeg
def test_video_length_is_measured(media):
    assert media_seconds(media["video"], "video") == pytest.approx(2.0, abs=0.2)


@needs_ffmpeg
def test_picture_counts_as_three_seconds(media):
    assert media_seconds(media["picture"], "picture") == PICTURE_SECONDS


@needs_ffmpeg
def test_music_length_is_measured(media):
    assert media_seconds(media["music"], "music") == pytest.approx(2.0, abs=0.2)


@needs_ffmpeg
def test_fake_file_is_refused(media):
    with pytest.raises(MediaError):
        media_seconds(media["fake_video"], "video")


@needs_ffmpeg
def test_mp4_with_only_sound_is_not_a_video(media):
    with pytest.raises(MediaError):
        media_seconds(media["sound_only_mp4"], "video")


@needs_ffmpeg
def test_music_file_used_as_picture_is_refused(media):
    with pytest.raises(MediaError):
        media_seconds(media["music"], "picture")


@needs_ffmpeg
def test_video_renamed_as_picture_is_refused(media):
    """Otherwise a 50 s video named .png would count as a 3 s picture."""
    with pytest.raises(MediaError):
        media_seconds(media["video_as_picture"], "picture")


@needs_ffmpeg
def test_picture_renamed_as_video_is_refused(media, tmp_path):
    still = tmp_path / "still.mp4"
    still.write_bytes(media["picture"].read_bytes())
    with pytest.raises(MediaError):
        media_seconds(still, "video")


@pytest.mark.parametrize(
    "value, seconds",
    [("12.5", 12.5), ("00:01:02.500000000", 62.5), ("01:00:00", 3600), (None, 0), ("N/A", 0)],
)
def test_lengths_are_read_in_both_written_forms(value, seconds):
    assert media_module._to_seconds(value) == pytest.approx(seconds)


def test_length_kept_on_a_stream_is_found():
    """Some WEBM/MKV files have no length on the file, only on a stream."""
    info = {"format": {}, "streams": [{"codec_type": "video", "tags": {"DURATION": "00:00:07.250000000"}}]}
    assert media_module._header_seconds(info) == pytest.approx(7.25)


@needs_ffmpeg
def test_file_with_no_written_length_is_measured_by_reading_it(media, monkeypatch):
    real_probe = media_module._probe

    def probe_without_lengths(path):
        info = real_probe(path)
        info["format"].pop("duration", None)
        for stream in info["streams"]:
            stream.pop("duration", None)
            stream.pop("tags", None)
        return info

    monkeypatch.setattr(media_module, "_probe", probe_without_lengths)
    assert media_seconds(media["video"], "video") == pytest.approx(2.0, abs=0.2)


@needs_ffmpeg
@pytest.mark.parametrize("kind", ["video", "picture"])
def test_thumbnail_is_made_for_video_and_picture(media, tmp_path, kind):
    target = tmp_path / "thumb.jpg"
    assert make_thumbnail(media[kind], target, kind, 2.0) is True
    assert target.read_bytes()[:2] == b"\xff\xd8"  # JPEG files start with these bytes


@needs_ffmpeg
def test_no_thumbnail_for_music(media, tmp_path):
    target = tmp_path / "thumb.jpg"
    assert make_thumbnail(media["music"], target, "music", 2.0) is False
    assert not target.exists()
