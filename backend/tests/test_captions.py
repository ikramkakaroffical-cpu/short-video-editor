"""Tests for captions from the voice: grouping words, checking corrected
captions, the sound-only FFmpeg command, and the real speech model."""

import wave
from pathlib import Path

import pytest

from app import captions
from app.captions import Caption, Word, check_captions, group_words
from app.render import Clip, build_audio_command, render_audio
from tests.conftest import FIXTURES, needs_ffmpeg


def words(*items):
    """words(("Hello", 0.0, 0.4), ...) -> Word list"""
    return [Word(text, start, end) for text, start, end in items]


# --- grouping ---

def test_up_to_three_words_per_caption():
    result = group_words(words(
        ("one", 0.0, 0.2), ("two", 0.3, 0.5), ("three", 0.6, 0.8), ("four", 0.9, 1.1),
    ))
    assert [c.text for c in result] == ["one two three", "four"]


def test_a_pause_starts_a_new_caption():
    result = group_words(words(("Hi", 0.0, 0.3), ("there", 1.5, 1.8)))
    assert [c.text for c in result] == ["Hi", "there"]


def test_end_of_sentence_starts_a_new_caption():
    result = group_words(words(("Hello.", 0.0, 0.4), ("Welcome", 0.5, 0.9), ("back", 1.0, 1.3)))
    assert [c.text for c in result] == ["Hello.", "Welcome back"]


def test_captions_follow_on_without_a_flicker_while_speaking():
    first, second = group_words(words(
        ("a", 0.0, 0.2), ("b", 0.3, 0.5), ("c", 0.6, 0.8), ("d", 1.0, 1.2),
    ))
    assert first.end == second.start == 1.0


def test_caption_lingers_a_little_before_a_pause_and_at_the_end():
    first, second = group_words(words(("Hi", 0.0, 0.3), ("there", 2.0, 2.4)))
    assert first.end == pytest.approx(0.3 + captions.LINGER_SECONDS)
    assert second.end == pytest.approx(2.4 + captions.LINGER_SECONDS)


def test_very_short_word_is_still_shown_long_enough():
    [caption] = group_words(words(("Oh", 1.0, 1.01)))
    assert caption.end - caption.start >= captions.MIN_SHOW_SECONDS


def test_a_very_short_caption_never_overlaps_the_next_one():
    first, second = group_words(words(("Yes.", 1.0, 1.05), ("Okay", 1.15, 1.5)))
    assert first.end <= second.start


def test_no_words_means_no_captions():
    assert group_words([]) == []


# --- checking corrected captions ---

def test_corrected_captions_are_tidied_and_emptied_ones_left_out():
    result = check_captions(
        [Caption(text=" Helo ​ world ", start=0, end=1), Caption(text="  ", start=1, end=2)],
        "clean", 10,
    )
    assert result == [Caption(text="Helo world", start=0, end=1)]


def test_captions_outside_the_video_are_left_out_and_late_ends_cut():
    result = check_captions(
        [Caption(text="late", start=12, end=13), Caption(text="edge", start=9, end=11)],
        "bold", 10,
    )
    assert result == [Caption(text="edge", start=9, end=10)]


@pytest.mark.parametrize(
    "lines, style, message",
    [
        ([Caption(text="hi", start=0, end=1)], "comic", "Caption styles can only be"),
        ([Caption(text="hi", start=float("nan"), end=1)], "bold", "must be numbers"),
        ([Caption(text="W" * 80, start=0, end=1)], "bold", "too long to fit"),
    ],
)
def test_bad_captions_are_refused_with_a_clear_message(lines, style, message):
    with pytest.raises(ValueError, match=message):
        check_captions(lines, style, 10)


# --- the sound the model listens to ---

def test_sound_only_command_has_no_picture_work():
    clips = [Clip(Path("a.mp4"), "video", 2.0, True), Clip(Path("b.jpg"), "picture", 3.0, False)]
    command = build_audio_command(clips, ["fade"], Path("out.wav"))
    graph = command[command.index("-filter_complex") + 1]
    assert "xfade" not in graph and "scale=" not in graph
    assert "acrossfade" in graph
    for setting in (["-ac", "1"], ["-ar", "16000"], ["-c:a", "pcm_s16le"]):
        at = command.index(setting[0])
        assert command[at:at + 2] == setting


@needs_ffmpeg
def test_joined_sound_matches_the_video_timing(media, tmp_path):
    clips = [Clip(media["speech_clip"], "video", 6.3, True),
             Clip(media["picture"], "picture", 3.0, False)]
    out = tmp_path / "sound.wav"
    render_audio(clips, ["fade"], out)
    with wave.open(str(out)) as wav:
        assert (wav.getframerate(), wav.getnchannels()) == (16000, 1)
        assert wav.getnframes() / 16000 == pytest.approx(6.3 + 3.0 - 0.5, abs=0.1)


def test_wav_in_the_wrong_format_is_refused(tmp_path):
    path = tmp_path / "stereo.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(44100)
        wav.writeframes(b"\x00" * 400)
    with pytest.raises(ValueError, match="16 kHz mono"):
        captions._read_wav(path)


@needs_ffmpeg
def test_hundreds_of_captions_still_render(media, tmp_path):
    """Each caption adds to FFmpeg's filter graph. 400 would be far longer than
    Windows allows on a command line, so the graph is passed in a file."""
    from app.render import render
    from app.text import TextItem

    lines = [Caption(text=f"word {i}", start=i * 0.007, end=(i + 1) * 0.007) for i in range(400)]
    checked = check_captions(lines, "clean", 3.0)
    texts = [TextItem(text=c.text, style="clean", start=c.start, end=c.end) for c in checked]
    out = tmp_path / "out.mp4"
    render([Clip(media["black_picture"], "picture", 3.0, False)], [], out, texts=texts)
    assert out.stat().st_size > 1000


# --- the real speech model (downloads about 145 MB the first time) ---

@pytest.mark.live
@needs_ffmpeg
def test_real_model_hears_the_words():
    language, heard = captions.listen(FIXTURES / "speech.wav", lambda fraction: None)
    text = " ".join(w.text for w in heard).lower()
    assert language == "en"
    for expected in ("hello", "welcome", "channel", "beach"):
        assert expected in text
    assert all(0 <= w.start <= w.end <= 6.5 for w in heard)


@pytest.mark.live
@needs_ffmpeg
def test_real_model_hears_nothing_in_silence(media, tmp_path):
    out = tmp_path / "silence.wav"
    render_audio([Clip(media["tall_silent"], "video", 1.5, False)], [], out)
    language, heard = captions.listen(out, lambda fraction: None)
    assert heard == [] and language is None
