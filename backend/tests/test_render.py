"""Tests for joining clips: the FFmpeg command, and real videos made with it."""

import json
import subprocess
from pathlib import Path

import pytest

from app.render import (
    TRANSITION_SECONDS, TRANSITIONS, Clip, RenderError, build_command, overlap, render,
    total_seconds,
)
from tests.conftest import needs_ffmpeg

A = Clip(Path("a.mp4"), "video", 4.0, True)
B = Clip(Path("b.jpg"), "picture", 3.0, False)
C = Clip(Path("c.mp4"), "video", 2.0, False)


def filters(command: list[str]) -> str:
    return command[command.index("-filter_complex") + 1]


# --- the command (no FFmpeg needed) ---

def test_length_is_clips_minus_overlaps():
    assert total_seconds([A, B, C], ["fade", "none"]) == pytest.approx(9.0 - TRANSITION_SECONDS)


def test_transition_never_takes_more_than_half_a_short_clip():
    short = Clip(Path("s.mp4"), "video", 0.4, True)
    assert overlap(A, short, "fade") == pytest.approx(0.2)
    assert overlap(A, short, "none") == 0


def test_every_clip_is_fitted_without_stretching():
    text = filters(build_command([A, B], ["fade"], Path("out.mp4")))
    assert text.count("force_original_aspect_ratio=decrease") == 2
    assert text.count("pad=1080:1920") == 2
    assert "fps=30" in text


def test_pictures_are_looped_for_their_length():
    command = build_command([B], [], Path("out.mp4"))
    at = command.index("b.jpg")
    assert command[at - 7:at - 1] == ["-loop", "1", "-framerate", "30", "-t", "3.000"]


def test_silent_clips_get_silence_and_sound_is_kept():
    text = filters(build_command([A, C], ["none"], Path("out.mp4")))
    assert "[0:a]" in text  # A's own sound
    assert "[1:a]" not in text  # C has no sound...
    assert "anullsrc" in text  # ...so it gets silence


def test_transitions_start_at_the_right_time():
    text = filters(build_command([A, B, C], ["fade", "wipeleft"], Path("out.mp4")))
    assert "xfade=transition=fade:duration=0.500:offset=3.500" in text
    assert "xfade=transition=wipeleft:duration=0.500:offset=6.000" in text
    assert text.count("acrossfade=d=0.500") == 2


def test_none_places_clips_one_after_the_other():
    text = filters(build_command([A, C], ["none"], Path("out.mp4")))
    assert "xfade" not in text
    assert "concat=n=2:v=1:a=0" in text


def test_output_is_capped_and_in_the_shorts_format():
    command = build_command([A, B], ["dissolve"], Path("out.mp4"))
    assert command[command.index("-t", command.index("-filter_complex")) + 1] == "6.500"
    for setting in [["-c:v", "libx264"], ["-c:a", "aac"], ["-r", "30"], ["-pix_fmt", "yuv420p"]]:
        at = command.index(setting[0], command.index("-filter_complex"))
        assert command[at:at + 2] == setting


@pytest.mark.parametrize(
    "clips, transitions, message",
    [
        ([], [], "at least one"),
        ([A, B], [], "one transition"),
        ([A, B], ["fade", "fade"], "one transition"),
        ([A, B], ["spin"], "can only be"),
    ],
)
def test_bad_plans_are_refused_with_a_clear_message(clips, transitions, message):
    with pytest.raises(ValueError, match=message):
        build_command(clips, transitions, Path("out.mp4"))


def test_after_a_straight_cut_the_clock_is_reset_for_the_next_transition():
    text = filters(build_command([A, C, B], ["none", "fade"], Path("out.mp4")))
    assert "concat=n=2:v=1:a=0,settb=1/30" in text


# --- real videos ---

def probe(path: Path) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
         str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


def shorts_facts(path: Path) -> dict:
    info = probe(path)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    return {
        "size": (video["width"], video["height"]),
        "fps": video["r_frame_rate"],
        "video": video["codec_name"],
        "audio": audio["codec_name"],
        "seconds": float(info["format"]["duration"]),
    }


@pytest.fixture
def clips(media):
    return {
        "wide": Clip(media["wide_with_sound"], "video", 2.0, True),
        "tall": Clip(media["tall_silent"], "video", 1.5, False),
        "picture": Clip(media["picture"], "picture", 3.0, False),
    }


@needs_ffmpeg
@pytest.mark.parametrize("transition", TRANSITIONS)
def test_each_transition_makes_a_real_shorts_video(clips, tmp_path, transition):
    output = tmp_path / "out.mp4"
    plan = [clips["wide"], clips["tall"]]
    render(plan, [transition], output)
    facts = shorts_facts(output)
    assert facts["size"] == (1080, 1920)
    assert facts["fps"] == "30/1"
    assert facts["video"] == "h264"
    assert facts["audio"] == "aac"
    assert facts["seconds"] == pytest.approx(total_seconds(plan, [transition]), abs=0.15)


@needs_ffmpeg
@pytest.mark.parametrize(
    "transitions",
    [["none", "fade"], ["fade", "none"], ["none", "slideleft", "none", "dissolve"]],
)
def test_straight_cuts_and_transitions_can_be_mixed(clips, tmp_path, transitions):
    """A transition right after a straight cut once broke FFmpeg; the chat will mix them."""
    pool = [clips["wide"], clips["tall"], clips["picture"]]
    plan = [pool[i % 3] for i in range(len(transitions) + 1)]
    output = tmp_path / "out.mp4"
    render(plan, transitions, output)
    assert shorts_facts(output)["seconds"] == pytest.approx(
        total_seconds(plan, transitions), abs=0.15
    )


@needs_ffmpeg
def test_mixed_clips_and_picture_with_progress(clips, tmp_path):
    output = tmp_path / "out.mp4"
    plan = [clips["tall"], clips["picture"], clips["wide"]]
    progress = []
    render(plan, ["fade", "none"], output, progress.append)
    assert shorts_facts(output)["seconds"] == pytest.approx(6.0, abs=0.15)
    assert progress[-1] == 1.0
    assert progress == sorted(progress)  # only ever goes forward


@needs_ffmpeg
def test_single_picture_becomes_a_three_second_video(clips, tmp_path):
    output = tmp_path / "out.mp4"
    render([clips["picture"]], [], output)
    assert shorts_facts(output)["seconds"] == pytest.approx(3.0, abs=0.15)


@needs_ffmpeg
def test_clip_that_lies_about_its_length_is_capped(clips, tmp_path):
    output = tmp_path / "out.mp4"
    # The file is really 2 s; pretend it said 1 s. The output must still be 1 s.
    liar = Clip(clips["wide"].path, "video", 1.0, True)
    render([liar], [], output)
    assert shorts_facts(output)["seconds"] == pytest.approx(1.0, abs=0.15)


@needs_ffmpeg
def test_failure_raises_and_leaves_no_file(tmp_path):
    output = tmp_path / "out.mp4"
    missing = Clip(tmp_path / "missing.mp4", "video", 2.0, False)
    with pytest.raises(RenderError):
        render([missing], [], output)
    assert not output.exists()
