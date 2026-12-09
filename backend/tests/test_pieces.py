"""Tests for cutting clips into pieces: the checks, the FFmpeg command, real
videos (length and which part of the clip is shown), and the API."""

import json
import subprocess
from pathlib import Path

import pytest

from app.pieces import (
    CLIP_MISSING_MESSAGE, MAX_PIECES, Piece, check_pieces, check_video_length, piece_seconds,
    whole_clips,
)
from app.render import Clip, _tempo, build_command, render, total_seconds
from app.uploads import Upload
from tests.conftest import make_test_app, needs_ffmpeg, upload, wait_for

CLIP = Upload(id="a" * 12, name="beach.mp4", kind="video", seconds=10.0, size=1, has_thumbnail=True)
PHOTO = Upload(id="b" * 12, name="sun.png", kind="picture", seconds=3.0, size=1, has_thumbnail=True)
SONG = Upload(id="c" * 12, name="song.mp3", kind="music", seconds=60.0, size=1, has_thumbnail=False)
FOUND = {u.id: u for u in (CLIP, PHOTO, SONG)}


def check(*pieces: Piece) -> list[Piece]:
    return check_pieces(list(pieces), FOUND)


# ----- Checking pieces -----


def test_a_trim_keeps_its_times_and_fills_in_the_end():
    [piece] = check(Piece(clip=CLIP.id, start=3))
    assert (piece.start, piece.end, piece.speed) == (3, 10, 1)
    assert piece_seconds(piece) == 7


def test_whole_clips_are_one_piece_each():
    pieces = check(*whole_clips([CLIP.id, PHOTO.id]))
    assert [(p.start, p.end) for p in pieces] == [(0, 10), (0, 3)]


def test_removing_a_middle_part_is_two_pieces_of_the_same_clip():
    pieces = check(Piece(clip=CLIP.id, end=6.5), Piece(clip=CLIP.id, start=7.5))
    assert sum(piece_seconds(p) for p in pieces) == 9


def test_speed_changes_how_long_a_piece_lasts():
    slow, fast = check(Piece(clip=CLIP.id, end=2, speed=0.5), Piece(clip=CLIP.id, speed=4))
    assert piece_seconds(slow) == 4
    assert piece_seconds(fast) == 2.5


def test_a_picture_piece_is_up_to_three_seconds_and_never_sped_up():
    [piece] = check(Piece(clip=PHOTO.id, end=2, speed=3))
    assert (piece.end, piece.speed) == (2, 1)
    with pytest.raises(ValueError, match="only 3 s long"):
        check(Piece(clip=PHOTO.id, end=5))


def test_an_end_a_hair_past_the_clip_is_taken_as_the_end():
    [piece] = check(Piece(clip=CLIP.id, end=10.03))
    assert piece.end == 10


@pytest.mark.parametrize("piece, message", [
    (Piece(clip=CLIP.id, start=-1), "can't start before 0 s"),
    (Piece(clip=CLIP.id, start=12), "starts at 12 s, but the clip is only 10 s long"),
    (Piece(clip=CLIP.id, end=11), "ends at 11 s, but the clip is only 10 s long"),
    (Piece(clip=CLIP.id, start=5, end=5), "end must be after the start"),
    (Piece(clip=CLIP.id, start=5, end=4), "end must be after the start"),
    (Piece(clip=CLIP.id, speed=0.1), "between 0.25x"),
    (Piece(clip=CLIP.id, speed=5), "and 4x"),
    (Piece(clip=CLIP.id, speed=0), "between 0.25x"),
    (Piece(clip=CLIP.id, start=1, end=1.1), "too short"),
    (Piece(clip=CLIP.id, end=float("nan")), "must be numbers"),
    (Piece(clip=CLIP.id, speed=float("inf")), "must be numbers"),
])
def test_impossible_pieces_are_explained(piece, message):
    with pytest.raises(ValueError, match=message) as error:
        check(Piece(clip=CLIP.id), piece)
    assert str(error.value).startswith('Piece 2 ("beach.mp4")')


@pytest.mark.parametrize("clip_id", ["f" * 12, SONG.id])
def test_unknown_clips_and_music_are_not_pieces(clip_id):
    with pytest.raises(ValueError, match="not found"):
        check(Piece(clip=clip_id))


def test_too_many_pieces_or_none_at_all():
    with pytest.raises(ValueError, match=f"at most {MAX_PIECES} pieces"):
        check(*[Piece(clip=CLIP.id)] * (MAX_PIECES + 1))
    with pytest.raises(ValueError, match="upload at least one"):
        check()


def test_the_finished_video_may_be_at_most_a_minute_and_a_half():
    check_video_length(90)
    with pytest.raises(ValueError, match="2:00 long. The limit is 1:30"):
        check_video_length(120)


# ----- The FFmpeg command -----


def filters(command: list[str]) -> str:
    return command[command.index("-filter_complex") + 1]


def test_a_piece_is_read_from_its_start_for_as_long_as_it_uses():
    piece = Clip(Path("a.mp4"), "video", seconds=2.0, has_audio=True, start=3.0, speed=2.0)
    command = build_command([piece], [], Path("out.mp4"))
    at = command.index("a.mp4")
    assert command[at - 5:at - 1] == ["-ss", "3.000", "-t", "4.000"]
    text = filters(command)
    assert "setpts=(PTS-STARTPTS)/2" in text
    assert "atempo=2" in text
    assert "trim=duration=2.000" in text


@pytest.mark.parametrize("speed, steps", [
    (1.5, "atempo=1.5"),
    (0.5, "atempo=0.5"),
    (0.25, "atempo=0.5,atempo=0.5"),
    (3, "atempo=2,atempo=1.5"),
    (4, "atempo=2,atempo=2"),
])
def test_big_speed_changes_use_several_sound_steps(speed, steps):
    assert _tempo(speed) == steps


def test_normal_speed_leaves_the_clock_alone():
    text = filters(build_command([Clip(Path("a.mp4"), "video", 2.0, True)], [], Path("o.mp4")))
    assert "atempo" not in text
    assert "setpts=PTS-STARTPTS," in text


# ----- Real videos -----


@pytest.fixture(scope="module")
def colours(tmp_path_factory):
    """A 6 s clip with sound: red for 2 s, then blue for 2 s, then green for 2 s."""
    path = tmp_path_factory.mktemp("colours") / "colours.mp4"
    graph = (
        "color=c=red:s=160x284:r=30:d=2[r];color=c=blue:s=160x284:r=30:d=2[b];"
        "color=c=lime:s=160x284:r=30:d=2[g];[r][b][g]concat=n=3[v]"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-filter_complex", graph,
         "-f", "lavfi", "-i", "sine=frequency=330:duration=6",
         "-map", "[v]", "-map", "0:a", "-pix_fmt", "yuv420p", "-c:a", "aac", str(path)],
        check=True, timeout=120,
    )
    return path


def facts(path: Path) -> dict:
    """The video's length and its sound's length."""
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
         str(path)], capture_output=True, text=True, check=True,
    ).stdout)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    return {"seconds": float(info["format"]["duration"]), "sound": float(audio["duration"])}


def colour_at(path: Path, seconds: float) -> str:
    """'red', 'blue' or 'green': the colour in the middle of the video at `seconds`."""
    rgb = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{seconds}", "-i", str(path), "-frames:v", "1",
         "-vf", "crop=40:40:520:940,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    return ["red", "green", "blue"][max(range(3), key=lambda i: rgb[i])]


def piece(path, start, seconds, speed=1.0):
    return Clip(path, "video", seconds=seconds, has_audio=True, start=start, speed=speed)


@needs_ffmpeg
def test_trimmed_start_shows_the_right_part(colours, tmp_path):
    output = tmp_path / "out.mp4"
    render([piece(colours, 2.0, 4.0)], [], output)  # from 2 s to the end
    assert facts(output)["seconds"] == pytest.approx(4.0, abs=0.15)
    assert facts(output)["sound"] == pytest.approx(4.0, abs=0.15)
    assert colour_at(output, 0.3) == "blue"
    assert colour_at(output, 3.5) == "green"


@needs_ffmpeg
def test_removed_middle_part_is_gone(colours, tmp_path):
    output = tmp_path / "out.mp4"
    plan = [piece(colours, 0.0, 2.0), piece(colours, 4.0, 2.0)]  # red, then green
    render(plan, ["none"], output)
    assert facts(output)["seconds"] == pytest.approx(4.0, abs=0.15)
    assert [colour_at(output, t) for t in (0.5, 1.8, 2.2, 3.5)] == ["red", "red", "green", "green"]


@needs_ffmpeg
def test_one_clip_split_and_reused_in_a_new_order(colours, tmp_path):
    output = tmp_path / "out.mp4"
    plan = [piece(colours, 4.0, 1.0), piece(colours, 0.0, 1.0), piece(colours, 4.5, 1.0)]
    render(plan, ["none", "fade"], output)
    assert facts(output)["seconds"] == pytest.approx(total_seconds(plan, ["none", "fade"]), abs=0.15)
    assert [colour_at(output, t) for t in (0.5, 1.3)] == ["green", "red"]
    assert colour_at(output, 2.3) == "green"


@needs_ffmpeg
@pytest.mark.parametrize("speed", [0.25, 0.5, 2.0, 4.0])
def test_speed_changes_the_length_of_picture_and_sound(colours, tmp_path, speed):
    output = tmp_path / "out.mp4"
    used = 2.0  # the blue part: 2 s of the clip
    render([piece(colours, 2.0, used / speed, speed)], [], output)
    assert facts(output)["seconds"] == pytest.approx(used / speed, abs=0.15)
    assert facts(output)["sound"] == pytest.approx(used / speed, abs=0.15)
    assert colour_at(output, used / speed / 2) == "blue"


@needs_ffmpeg
def test_fast_piece_reaches_further_into_the_clip(colours, tmp_path):
    output = tmp_path / "out.mp4"
    render([piece(colours, 0.0, 2.0, speed=3.0)], [], output)  # 6 s of clip in 2 s
    assert [colour_at(output, t) for t in (0.3, 1.0, 1.7)] == ["red", "blue", "green"]


# ----- Through the API -----


@pytest.fixture
def app(tmp_path):
    with make_test_app(tmp_path) as client:
        yield client


def make(client, plan) -> dict:
    response = client.post("/api/video", json=plan)
    assert response.status_code == 202, response.text
    return wait_for(client, "/api/video")


@needs_ffmpeg
def test_make_a_video_from_pieces(app, media, tmp_path):
    clip = upload(app, media["wide_with_sound"])  # 2 s
    photo = upload(app, media["picture"])
    job = make(app, {
        "pieces": [
            {"clip": clip, "start": 0.5, "end": 1.5, "speed": 0.5},  # 2 s of slow motion
            {"clip": photo, "start": 0, "end": 1.5},
            {"clip": clip, "start": 1, "speed": 2},  # 0.5 s, fast
        ],
        "transitions": ["none", "none"],
    })
    assert job["state"] == "done", job
    seconds = facts(tmp_path / "outputs" / job["video"])["seconds"]
    assert seconds == pytest.approx(4.0, abs=0.2)


@needs_ffmpeg
def test_whole_clips_still_work_without_pieces(app, media, tmp_path):
    clip = upload(app, media["wide_with_sound"])
    job = make(app, {"clips": [clip, clip], "transitions": ["none"]})
    assert facts(tmp_path / "outputs" / job["video"])["seconds"] == pytest.approx(4.0, abs=0.2)


@needs_ffmpeg
@pytest.mark.parametrize("pieces, transitions, message", [
    ([{"clip": "{clip}", "start": 5}], [], "starts at 5 s, but the clip is only 2 s long"),
    ([{"clip": "{clip}", "speed": 9}], [], "speed must be between"),
    ([{"clip": "nothere12345"}], [], CLIP_MISSING_MESSAGE),
    ([{"clip": "{clip}"}, {"clip": "{clip}"}], [], "one transition between each two"),
    ([], [], "upload at least one"),
])
def test_bad_pieces_are_refused_before_starting(app, media, pieces, transitions, message):
    clip = upload(app, media["wide_with_sound"])
    pieces = [{**p, "clip": p["clip"].replace("{clip}", clip)} for p in pieces]
    response = app.post("/api/video", json={"pieces": pieces, "transitions": transitions})
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert app.get("/api/video").json()["state"] == "idle"


@needs_ffmpeg
def test_slow_motion_cannot_make_the_video_too_long(app, media):
    clip = upload(app, media["long_video"])  # 50 s
    response = app.post("/api/video", json={
        "pieces": [{"clip": clip, "speed": 0.5}], "transitions": [],
    })
    assert response.status_code == 400
    assert "1:40 long. The limit is 1:30" in response.json()["detail"]


@needs_ffmpeg
def test_captions_are_found_for_the_pieces(tmp_path, media):
    heard = []

    def listener(sound, on_progress):
        heard.append(facts_of_wav(sound))
        return "en", []

    from app.caption_job import CaptionFinder
    with make_test_app(tmp_path, caption_finder=CaptionFinder(listener=listener)) as client:
        clip = upload(client, media["wide_with_sound"])
        pieces = [{"clip": clip, "start": 0.5, "end": 1.5, "speed": 0.5}, {"clip": clip, "start": 1.5}]
        response = client.post("/api/captions", json={"pieces": pieces, "transitions": ["none"]})
        assert response.status_code == 202, response.text
        job = wait_for(client, "/api/captions")
    # The sound listened to is the cut video's: 2 s of slow motion + 0.5 s.
    assert heard[0] == pytest.approx(2.5, abs=0.15)
    assert job["clips"] == [clip, clip]
    assert job["pieces"] == [
        {"clip": clip, "start": 0.5, "end": 1.5, "speed": 0.5, "fit": "fit", "keep": "centre"},
        {"clip": clip, "start": 1.5, "end": 2.0, "speed": 1.0, "fit": "fit", "keep": "centre"},
    ]


def facts_of_wav(path: Path) -> float:
    import wave
    with wave.open(str(path)) as sound:
        return sound.getnframes() / sound.getframerate()


def test_the_list_offers_speeds_and_limits(app):
    body = app.get("/api/uploads").json()
    assert body["speeds"] == [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
    assert body["max_pieces"] == MAX_PIECES
    assert body["max_video_seconds"] == 90


# ----- The chat cuts clips -----

from app.chat import AiPiece, AiText  # noqa: E402
from app.key_store import KeyStore  # noqa: E402
from tests.test_chat_api import KEY, FakeClaude, app_with, edit, say  # noqa: E402


@needs_ffmpeg
def test_the_chat_cuts_and_its_pieces_are_checked(tmp_path, media):
    body, (clip, photo) = app_with(
        tmp_path, media,
        lambda ids: edit(
            reply="Cut the first half second and slowed the end down. Making it now.",
            pieces=[AiPiece(clip=ids[0], start=0.5, end=None, speed=1, fit="fit", keep="centre"),
                    AiPiece(clip=ids[1], start=0, end=2, speed=1, fit="fit", keep="centre"),
                    AiPiece(clip=ids[0], start=1.5, end=2, speed=0.5, fit="fit", keep="centre")],
            texts=[AiText(text="Hi", style="bold", start=0, end=None)],
            action="make_video",
        ),
        files=("wide_with_sound", "picture"),
    )
    assert body["note"] is None, body
    assert body["action"] == "make_video"
    pieces = body["edit"]["pieces"]
    assert [(p["clip"], p["start"], p["speed"]) for p in pieces] == [
        (clip, 0.5, 1), (photo, 0, 1), (clip, 1.5, 0.5),
    ]
    assert pieces[0]["end"] == pytest.approx(2.0, abs=0.05)  # "until the end" filled in
    # The text lasts until the end of the cut video: 1.5 + 2 + 1 - two 0.5 s fades.
    assert body["edit"]["texts"][0]["end"] == pytest.approx(3.5, abs=0.05)


@needs_ffmpeg
def test_an_empty_piece_list_goes_back_to_whole_clips(tmp_path, media):
    body, _ = app_with(tmp_path, media, lambda ids: edit(pieces=[], action="make_video"))
    assert body["edit"]["pieces"] == []
    assert body["note"] is None


@needs_ffmpeg
@pytest.mark.parametrize("bad, message", [
    (lambda ids: [AiPiece(clip=ids[0], start=0, end=9, speed=1, fit="fit", keep="centre")], "but the clip is only 2 s long"),
    (lambda ids: [AiPiece(clip=ids[0], start=0, end=None, speed=10, fit="fit", keep="centre")], "speed must be between"),
    (lambda ids: [AiPiece(clip="madeupid1234", start=0, end=None, speed=1, fit="fit", keep="centre")], "not found"),
    (lambda ids: [AiPiece(clip=ids[0], start=0, end=None, speed=0.25, fit="fit", keep="centre")] * 12, "The limit is 1:30"),
])
def test_an_impossible_cut_is_explained_and_nothing_changes(tmp_path, media, bad, message):
    body, _ = app_with(
        tmp_path, media, lambda ids: edit(pieces=bad(ids), action="make_video"),
        files=("wide_with_sound",),
    )
    assert body["edit"] is None
    assert body["action"] == "none"
    assert body["note"].startswith("Hmm, I couldn't do that one:")
    assert message in body["note"]


@needs_ffmpeg
def test_texts_kept_must_still_fit_the_shorter_video(tmp_path, media):
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude()
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        clip = upload(client, media["wide_with_sound"])
        claude.answer = edit(pieces=[AiPiece(clip=clip, start=0, end=1, speed=1, fit="fit", keep="centre")], action="make_video")
        current = {"texts": [{"text": "Late", "style": "bold", "start": 1.5, "end": None}]}
        body = say(client, "keep only the first second", current=current).json()
    assert body["edit"] is None
    assert "Hmm, I couldn't do that one:" in body["note"]


@needs_ffmpeg
def test_claude_is_told_the_current_pieces_and_how_to_cut(tmp_path, media):
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude()
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        clip = upload(client, media["wide_with_sound"], name="beach.mp4")
        say(client, "what now?")
        current = {"pieces": [{"clip": clip, "start": 0.5, "end": 1.5, "speed": 0.5}],
                   "transition": "none"}
        say(client, "and now?", current=current)
    whole, cut = (c["system"] for c in claude.calls)
    assert "the video uses: whole clips, in the order above (not cut)" in whole
    assert "video length with these settings: 2.0 s" in whole
    assert f'1. clip {clip} ("beach.mp4") from 0.5 s to 1.5 s, speed 0.5x' in cut
    assert "video length with these settings: 2.0 s" in cut  # 1 s of clip at half speed
    assert "Remove a middle part" in cut
    assert "can't cut" not in cut


@needs_ffmpeg
def test_pieces_of_a_deleted_clip_fall_back_to_whole_clips(tmp_path, media):
    store = KeyStore(tmp_path / "api_key.json")
    store.save(KEY)
    claude = FakeClaude()
    with make_test_app(tmp_path, key_store=store, planner=claude) as client:
        upload(client, media["wide_with_sound"])
        current = {"pieces": [{"clip": "deleted12345", "start": 0, "end": 1, "speed": 1}]}
        response = say(client, "hello", current=current)
    assert response.status_code == 200
    assert "whole clips, in the order above" in claude.calls[0]["system"]


# ----- The real Claude cuts (needs CLAUDE_API_KEY in .env) -----

import os  # noqa: E402

from tests import test_chat_api  # noqa: E402,F401  (loads .env)


@pytest.mark.live
@needs_ffmpeg
@pytest.mark.skipif(not os.environ.get("CLAUDE_API_KEY"), reason="no CLAUDE_API_KEY in .env")
def test_live_claude_cuts_clips(tmp_path, media):
    store = KeyStore(tmp_path / "api_key.json")
    store.save(os.environ["CLAUDE_API_KEY"])
    with make_test_app(tmp_path, key_store=store) as client:
        walk = upload(client, media["long_video"], "walk.mp4")  # 50 s
        trimmed = say(client, "Cut the first 10 seconds of the walk clip, play the rest at "
                              "double speed, and make the video.").json()
        shorter = say(client, "Make the video exactly 10 seconds long and make it.").json()
    assert trimmed["action"] == "make_video", trimmed
    [piece] = trimmed["edit"]["pieces"]
    assert piece["clip"] == walk
    assert piece["start"] == pytest.approx(10, abs=0.5)
    assert piece["end"] == pytest.approx(50, abs=0.5)
    assert piece["speed"] == 2
    assert shorter["action"] == "make_video", shorter
    total = sum((p["end"] - p["start"]) / p["speed"] for p in shorter["edit"]["pieces"])
    transitions = 0.5 * (len(shorter["edit"]["pieces"]) - 1)  # with the default fade
    assert total - transitions == pytest.approx(10, abs=1.5)


# ----- Review fixes -----


@needs_ffmpeg
def test_cut_video_with_fades_slow_motion_music_and_text(colours, media, tmp_path):
    from app.render import Music
    from app.text import TextItem
    output = tmp_path / "out.mp4"
    plan = [piece(colours, 0.0, 1.0), piece(colours, 2.0, 2.0, speed=0.5),
            piece(colours, 4.0, 0.25), piece(colours, 5.0, 1.0, speed=2.0)]
    transitions = ["fade", "dissolve", "fade"]
    expected = total_seconds(plan, transitions)
    texts = [TextItem(text="Hi", style="bold", start=0, end=expected)]
    render(plan, transitions, output, texts=texts, music=Music(media["music_tone"], "loud"))
    assert facts(output)["seconds"] == pytest.approx(expected, abs=0.15)
    assert facts(output)["sound"] == pytest.approx(expected, abs=0.15)
    assert colour_at(output, 1.5) == "blue"  # the slow piece


@needs_ffmpeg
def test_each_clip_is_checked_for_sound_once(app, media, monkeypatch):
    from app import main as main_module
    clip = upload(app, media["wide_with_sound"])
    asked = []
    real = main_module.has_audio
    monkeypatch.setattr(main_module, "has_audio", lambda path: asked.append(path) or real(path))
    pieces = [{"clip": clip, "start": 0, "end": 0.5}, {"clip": clip, "start": 1}]
    assert app.post("/api/video", json={"pieces": pieces, "transitions": ["none"]}).status_code == 202
    wait_for(app, "/api/video")
    assert len(asked) == 1


def test_odd_characters_in_a_name_are_left_out_of_messages():
    odd = CLIP.model_copy(update={"name": "beach\n\u202emp4.mp4"})
    with pytest.raises(ValueError) as error:
        check_pieces([Piece(clip=CLIP.id, start=20)], {CLIP.id: odd})
    assert str(error.value).startswith('Piece 1 ("beachmp4.mp4")')
