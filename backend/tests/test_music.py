"""Tests for background music: the FFmpeg command, real videos whose sound is
measured, and the API. The test music is a 1500 Hz tone and the clips' "voice"
a 330 Hz tone, so the music can be measured on its own by its pitch."""

import re
import subprocess
from pathlib import Path

import pytest

from app.media import PICTURE_SECONDS
from app.render import (
    MUSIC_FADE_SECONDS, MUSIC_LEVELS, Clip, Music, build_command, render, total_seconds,
)
from tests.conftest import make_test_app, needs_ffmpeg, upload, wait_for

VOICE = Clip(Path("talk.mp4"), "video", 4.0, True)
PICTURE = Clip(Path("photo.jpg"), "picture", 3.0, False)
SONG = Music(Path("song.mp3"), "medium")


def graph(command: list[str]) -> str:
    return command[command.index("-filter_complex") + 1]


# --- the command (no FFmpeg needed) ---

def test_music_is_the_last_input_and_loops():
    command = build_command([VOICE, PICTURE], ["fade"], Path("out.mp4"), music=SONG)
    at = command.index("song.mp3")
    assert command[at - 3:at] == ["-stream_loop", "-1", "-i"]
    assert "[2:a]" in graph(command)  # inputs 0 and 1 are the clips


def test_music_is_turned_down_cut_to_length_and_faded_out():
    command = build_command([VOICE, PICTURE], ["fade"], Path("out.mp4"), music=SONG)
    length = total_seconds([VOICE, PICTURE], ["fade"])  # 6.5 s
    text = graph(command)
    assert f"volume={MUSIC_LEVELS['medium']}" in text
    assert f"atrim=duration={length:.3f}" in text
    assert f"afade=t=out:st={length - MUSIC_FADE_SECONDS:.3f}:d={MUSIC_FADE_SECONDS:.3f}" in text


def test_music_ducks_under_the_clips_sound_which_stays_full_volume():
    text = graph(build_command([VOICE], [], Path("out.mp4"), music=SONG))
    assert "[music][duckkey]sidechaincompress" in text
    assert "amix=inputs=2:duration=first:normalize=0[withmusic]" in text
    command = build_command([VOICE], [], Path("out.mp4"), music=SONG)
    assert command[command.index("-map", command.index("-map") + 1) + 1] == "[withmusic]"


def test_fade_is_never_longer_than_half_a_short_video():
    short = Clip(Path("a.mp4"), "video", 1.0, True)
    text = graph(build_command([short], [], Path("out.mp4"), music=SONG))
    assert "afade=t=out:st=0.500:d=0.500" in text


def test_without_music_nothing_changes():
    command = build_command([VOICE], [], Path("out.mp4"))
    assert "-stream_loop" not in command
    assert "sidechaincompress" not in graph(command)


def test_unknown_volume_is_refused():
    with pytest.raises(ValueError, match="Music volume can only be"):
        build_command([VOICE], [], Path("out.mp4"), music=Music(Path("s.mp3"), "deafening"))


# --- real videos, measured ---

def music_loudness(video: Path, start: float, end: float) -> float:
    """Loudness in dB of just the music's pitch (1500 Hz) between start and end."""
    result = subprocess.run(
        ["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(end - start), "-i", str(video),
         "-af", "bandpass=f=1500:width_type=q:w=8,astats=metadata=0", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    levels = re.findall(r"RMS level dB: (-?[\d.]+|-inf)", result.stderr)
    return float("-inf") if not levels or levels[-1] == "-inf" else float(levels[-1])


def video_seconds(video: Path) -> float:
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    ).stdout)


@pytest.fixture
def make(media, tmp_path):
    """make(clip names, transitions, level) -> path of a finished video with music."""

    def build(names, transitions, level="medium"):
        kinds = {"wide_with_sound": ("video", 2.0, True),
                 "black_picture": ("picture", PICTURE_SECONDS, False)}
        clips = [Clip(media[n], kinds[n][0], kinds[n][1], kinds[n][2]) for n in names]
        out = tmp_path / f"{level}-{len(names)}.mp4"
        render(clips, transitions, out, music=Music(media["music_tone"], level))
        return out

    return build


@needs_ffmpeg
def test_music_can_be_heard_and_the_length_is_unchanged(make):
    video = make(["black_picture"], [])
    assert video_seconds(video) == pytest.approx(3.0, abs=0.1)
    assert music_loudness(video, 0.3, 0.9) > -50


@needs_ffmpeg
def test_loud_is_louder_than_quiet(make):
    quiet = music_loudness(make(["black_picture"], [], "quiet"), 0.3, 0.9)
    loud = music_loudness(make(["black_picture"], [], "loud"), 0.3, 0.9)
    assert loud > quiet + 6


@needs_ffmpeg
def test_music_ducks_while_the_clips_sound_plays(make):
    # 2 s clip with a steady "voice", then a silent 3 s picture.
    video = make(["wide_with_sound", "black_picture"], ["none"])
    while_voice = music_loudness(video, 0.4, 1.6)
    while_silent = music_loudness(video, 2.4, 2.9)
    assert while_silent > while_voice + 3


@needs_ffmpeg
def test_short_music_loops_until_the_end(make):
    video = make(["wide_with_sound", "black_picture"], ["none"])  # 5 s video, 1.5 s music
    assert music_loudness(video, 2.4, 2.9) > -60  # still playing after the song ended once


@needs_ffmpeg
def test_music_fades_out_at_the_end(make):
    video = make(["black_picture"], [])
    middle = music_loudness(video, 0.3, 0.9)
    last_moment = music_loudness(video, 2.88, 3.0)
    assert last_moment < middle - 10


# --- the API ---

@pytest.fixture
def client(tmp_path):
    with make_test_app(tmp_path) as c:
        yield c


@needs_ffmpeg
def test_list_offers_the_music_levels(client):
    assert client.get("/api/uploads").json()["music_levels"] == ["quiet", "medium", "loud"]


@needs_ffmpeg
def test_make_a_video_with_music(client, media):
    clip = upload(client, media["wide_with_sound"])
    song = upload(client, media["music"])
    plan = {"clips": [clip], "transitions": [], "music": {"id": song, "volume": "loud"}}
    assert client.post("/api/video", json=plan).status_code == 202
    assert wait_for(client, "/api/video")["state"] == "done"


@needs_ffmpeg
@pytest.mark.parametrize(
    "music, message",
    [
        ({"id": "CLIP", "volume": "medium"}, "music file was not found"),  # a clip, not music
        ({"id": "aaaaaaaaaaaa", "volume": "medium"}, "music file was not found"),
        ({"id": "SONG", "volume": "deafening"}, "Music volume can only be"),
    ],
)
def test_bad_music_choices_are_refused(client, media, music, message):
    ids = {"CLIP": upload(client, media["video"]), "SONG": upload(client, media["music"])}
    music = {**music, "id": ids.get(music["id"], music["id"])}
    response = client.post(
        "/api/video", json={"clips": [ids["CLIP"]], "transitions": [], "music": music}
    )
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert client.get("/api/video").json()["state"] == "idle"
