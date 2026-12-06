"""Tests for text on the video: checking, line breaks, FFmpeg filters, and
real videos whose pixels show the text in the right place and colour."""

import subprocess
from pathlib import Path

import pytest

from app import ffmpeg_check
from app.render import Clip, build_command, render
from app.text import (
    MAX_LINES, SAFE_LEFT_RIGHT, SAFE_WIDTH, STYLES, TextItem, _width, check_texts, layout,
    text_files, text_filters,
)
from tests.conftest import needs_ffmpeg


def item(text="Hello", style="bold", start=0.0, end=None):
    return TextItem(text=text, style=style, start=start, end=end)


# --- checking ---

def test_extra_spaces_and_line_breaks_are_tidied():
    [cleaned] = check_texts([item("  Hello \n  world  ")], 10)
    assert cleaned.text == "Hello world"


def test_invisible_and_control_characters_are_removed():
    [cleaned] = check_texts([item("Hi​ there\x00\x07")], 10)
    assert cleaned.text == "Hi there"


def test_text_of_only_invisible_characters_counts_as_empty():
    with pytest.raises(ValueError, match="empty"):
        check_texts([item("​﻿‍")], 10)


@pytest.mark.parametrize("start, end", [(float("nan"), None), (0, float("nan"))])
def test_times_that_are_not_numbers_are_refused(start, end):
    with pytest.raises(ValueError, match="must be numbers of seconds"):
        check_texts([item(start=start, end=end)], 10)


def test_no_end_means_until_the_end_and_late_ends_are_cut():
    first, second = check_texts([item(), item(start=2, end=99)], 10)
    assert first.end == 10
    assert second.end == 10


@pytest.mark.parametrize(
    "items, message",
    [
        ([item("   ")], "empty"),
        ([item("x" * 81)], "up to 80 characters"),
        ([item(style="sparkly")], "styles can only be"),
        ([item(start=10)], "starts after the video ends"),
        ([item(start=-1)], "starts after the video ends"),
        ([item(start=3, end=3)], "end after it starts"),
        ([item()] * 11, "up to 10 texts"),
    ],
)
def test_bad_texts_are_refused_with_a_clear_message(items, message):
    with pytest.raises(ValueError, match=message):
        check_texts(items, 10)


# --- line breaks ---

FULL_LENGTH_SENTENCE = "Wonderful moments with my friends and family by the sea at sunset, 100% worth it"


@pytest.mark.parametrize("style_name", list(STYLES))
def test_a_full_length_sentence_fits_in_every_style_inside_the_safe_area(style_name):
    assert len(FULL_LENGTH_SENTENCE) == 80  # the longest text allowed
    style = STYLES[style_name]
    size, lines = layout(FULL_LENGTH_SENTENCE, style)
    assert 1 <= len(lines) <= MAX_LINES
    assert all(_width(line, size) <= style.line_width for line in lines)
    assert " ".join(lines) == FULL_LENGTH_SENTENCE  # nothing lost or changed


@pytest.mark.parametrize("style_name", list(STYLES))
def test_wide_capital_letters_still_fit_inside_the_safe_area(style_name):
    style = STYLES[style_name]
    size, lines = layout("WOW MMM BIG NEWS TODAY", style)
    assert all(_width(line, size) <= style.line_width for line in lines)


def test_short_text_stays_on_one_line_at_full_size():
    assert layout("Day 1", STYLES["bold"]) == (96, ["Day 1"])


def test_long_text_gets_smaller_before_it_is_refused():
    size, lines = layout("A sunny day out with all of my best friends at the beach", STYLES["bold"])
    assert size < 96
    assert len(lines) <= MAX_LINES


def test_text_too_long_even_when_small_is_refused():
    with pytest.raises(ValueError, match="too long to fit"):
        layout("W" * 80, STYLES["bold"])


def test_very_long_word_is_cut_into_pieces():
    size, lines = layout("Supercalifragilisticexpialidocious", STYLES["clean"])
    assert "".join(lines) == "Supercalifragilisticexpialidocious"
    assert all(_width(line, size) <= STYLES["clean"].line_width for line in lines)


# --- FFmpeg filters ---

def test_words_go_in_files_and_are_shown_as_typed():
    texts = check_texts([item("100% real: it's 'quoted' \\ yes", style="clean", start=1, end=2)], 5)
    files = text_files(texts)
    assert " ".join(files.values()) == "100% real: it's 'quoted' \\ yes"
    for f in text_filters(texts):
        assert "enable='between(t,1.000,2.000)'" in f
        assert "100%" not in f  # the words never go into the command itself
        if f.startswith("drawtext"):
            assert "expansion=none" in f
            assert any(f"textfile={name}" in f for name in files)


def test_each_style_has_its_look():
    bold = text_filters(check_texts([item(style="bold")], 5))
    clean = text_filters(check_texts([item(style="clean")], 5))
    highlight = text_filters(check_texts([item(style="highlight")], 5))
    assert "borderw=6" in bold[0] and "box=1" not in bold[0]
    assert clean[0].startswith("drawbox") and "color=black@0.65" in clean[0]
    assert "box=1" not in clean[1]
    assert "boxcolor=0xFFD400" in highlight[0] and "fontcolor=0x111111" in highlight[0]


def test_clean_has_one_bar_across_the_safe_area_behind_all_lines():
    long_text = "Day 1 in Lisbon and the food is amazing, honestly the best trip"
    filters = text_filters(check_texts([item(long_text, style="clean")], 5))
    bars = [f for f in filters if f.startswith("drawbox")]
    lines = [f for f in filters if f.startswith("drawtext")]
    assert len(bars) == 1 and len(lines) >= 2
    assert f"x={SAFE_LEFT_RIGHT}:" in bars[0] and f"w={SAFE_WIDTH}:" in bars[0]


def test_ffmpeg_check_also_needs_text_drawing(monkeypatch):
    class NoDrawtext:
        stdout = " T.. drawbox V->V Draw a box\n ... scale V->V Scale the input\n"

    monkeypatch.setattr(ffmpeg_check.subprocess, "run", lambda *a, **k: NoDrawtext())
    assert ffmpeg_check._can_draw_text() is False


@needs_ffmpeg
def test_this_computers_ffmpeg_can_draw_text():
    assert ffmpeg_check._can_draw_text() is True


def test_command_draws_text_on_the_finished_video():
    clip = Clip(Path("a.mp4"), "video", 4.0, False)
    texts = check_texts([item()], 4)
    command = build_command([clip], [], Path("out.mp4"), texts)
    graph = command[command.index("-filter_complex") + 1]
    assert "drawtext=fontfile=font.ttf" in graph
    assert command[command.index("-map") + 1] == "[vtext]"


def test_command_without_text_has_no_drawtext():
    clip = Clip(Path("a.mp4"), "video", 4.0, False)
    command = build_command([clip], [], Path("out.mp4"))
    assert "drawtext" not in command[command.index("-filter_complex") + 1]


# --- real videos, checked by their pixels ---

SMALL_W, SMALL_H = 108, 192  # frames are shrunk 10x to check them quickly


def frame_pixels(video: Path, second: float) -> bytes:
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(video), "-frames:v", "1",
         "-vf", f"scale={SMALL_W}:{SMALL_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    )
    return result.stdout


def count(pixels: bytes, top: int, bottom: int, test) -> int:
    """How many pixels between rows top and bottom (full-size rows) pass `test`."""
    hits = 0
    for y in range(top // 10, bottom // 10):
        for x in range(SMALL_W):
            at = (y * SMALL_W + x) * 3
            if test(*pixels[at:at + 3]):
                hits += 1
    return hits


def white(r, g, b):
    return r > 200 and g > 200 and b > 200


def yellow(r, g, b):
    return r > 200 and g > 170 and b < 80


@pytest.fixture
def black_clip(media):
    return Clip(media["black_picture"], "picture", 3.0, False)


@needs_ffmpeg
def test_bold_is_white_in_the_centre(black_clip, tmp_path):
    out = tmp_path / "out.mp4"
    render([black_clip], [], out, texts=check_texts([item("BIG NEWS", "bold")], 3))
    pixels = frame_pixels(out, 1)
    assert count(pixels, 860, 1060, white) > 20
    assert count(pixels, 0, 600, white) == 0
    assert count(pixels, 1400, 1920, white) == 0


@needs_ffmpeg
def test_highlight_is_a_yellow_box_at_the_top(black_clip, tmp_path):
    out = tmp_path / "out.mp4"
    render([black_clip], [], out, texts=check_texts([item("Follow me", "highlight")], 3))
    pixels = frame_pixels(out, 1)
    assert count(pixels, 250, 380, yellow) > 20
    assert count(pixels, 600, 1920, yellow) == 0


@needs_ffmpeg
def test_clean_is_white_text_at_the_bottom(black_clip, tmp_path):
    out = tmp_path / "out.mp4"
    render([black_clip], [], out, texts=check_texts([item("Day 1 in Lisbon", "clean")], 3))
    pixels = frame_pixels(out, 1)
    assert count(pixels, 1400, 1560, white) > 10
    assert count(pixels, 0, 1300, white) == 0


@needs_ffmpeg
def test_text_only_shows_between_its_times(black_clip, tmp_path):
    out = tmp_path / "out.mp4"
    render([black_clip], [], out, texts=check_texts([item("Now", "bold", start=0, end=1)], 3))
    assert count(frame_pixels(out, 0.5), 860, 1060, white) > 5
    assert count(frame_pixels(out, 2.0), 0, 1920, white) == 0


@needs_ffmpeg
def test_special_characters_render(black_clip, tmp_path):
    out = tmp_path / "out.mp4"
    texts = check_texts([item("100%: it's \"fine\" \\ ok", "bold")], 3)
    render([black_clip], [], out, texts=texts)
    assert count(frame_pixels(out, 1), 860, 1060, white) > 20
