"""Words drawn on top of the video by FFmpeg, in three ready styles:

    bold       large white text with a black outline, in the centre
    clean      white text on one dark bar, at the bottom
    highlight  dark text on a yellow box, at the top

All styles use one font shipped with the app (fonts/Montserrat-Bold.ttf, SIL
Open Font License, see fonts/OFL.txt), so text looks the same on every computer.
Line breaks are worked out by measuring the words in that font (with Pillow),
so every line fits inside the safe area.

Each line is drawn by its own FFmpeg "drawtext" filter and centred on its own.
The words are passed to FFmpeg in small text files (text_files), not inside the
command, so characters like % : ' and \\ are shown exactly as typed.
"""

import math
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Iterator, Literal

from PIL import ImageFont
from pydantic import BaseModel

FONT_FILE = Path(__file__).parent / "fonts" / "Montserrat-Bold.ttf"

MAX_TEXT_CHARS = 80
MAX_TEXT_ITEMS = 10
MAX_LINES = 3

# Where text may go on the 1080x1920 picture. TikTok, Reels and Shorts put
# their own buttons near the edges, so text stays inside this safe area.
SAFE_LEFT_RIGHT = 80
SAFE_TOP = 260
SAFE_BOTTOM = 1920 - 380
SAFE_WIDTH = 1080 - 2 * SAFE_LEFT_RIGHT

# If a text doesn't fit in MAX_LINES at its style's size, it is made this much
# smaller at a time, down to the style's smallest size.
SIZE_STEP = 4


@dataclass(frozen=True)
class Style:
    size: int  # font size in pixels
    min_size: int  # smallest size used for long text
    color: str
    place: Literal["center", "bottom", "top"]
    outline: int = 0  # black outline around the letters (pixels)
    line_box: str | None = None  # colour of a box behind each line
    bar: str | None = None  # colour of one bar behind all the lines
    padding: int = 0  # space between the letters and the box or bar edge

    @property
    def line_width(self) -> float:
        """How wide a line's letters may be, so outline, box or bar stay in the safe area."""
        return SAFE_WIDTH - 2 * (self.outline + self.padding)


STYLES = {
    "bold": Style(size=96, min_size=56, color="white", place="center", outline=6),
    "clean": Style(size=60, min_size=44, color="white", place="bottom",
                   bar="black@0.65", padding=28),
    "highlight": Style(size=60, min_size=44, color="0x111111", place="top",
                       line_box="0xFFD400", padding=18),
}


class TextItem(BaseModel):
    """One piece of text: its words, style, and when it shows (in seconds of the
    finished video). No end means "until the end of the video"."""

    text: str
    style: str
    start: float = 0.0
    end: float | None = None


# --- measuring and line breaks ---

@lru_cache(maxsize=None)
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_FILE), size)


def _width(text: str, size: int) -> float:
    """How many pixels wide this text is in the app's font."""
    return _font(size).getlength(text)


def _wrap(text: str, size: int, max_width: float) -> list[str]:
    """Split text into lines no wider than max_width, measured with the real font."""
    lines, current = [], ""
    for word in text.split():
        # A single word wider than a whole line is cut into pieces.
        while _width(word, size) > max_width:
            cut = len(word) - 1
            while cut > 1 and _width(word[:cut], size) > max_width:
                cut -= 1
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:cut])
            word = word[cut:]
        candidate = f"{current} {word}".strip()
        if _width(candidate, size) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def layout(text: str, style: Style) -> tuple[int, list[str]]:
    """The font size and lines for this text: the style's own size if it fits
    in MAX_LINES lines, otherwise a little smaller. Raises ValueError if it
    doesn't fit even at the smallest size."""
    for size in range(style.size, style.min_size - 1, -SIZE_STEP):
        lines = _wrap(text, size, style.line_width)
        if len(lines) <= MAX_LINES:
            return size, lines
    raise ValueError(f'"{text[:30]}…" is too long to fit on the video. Please make it shorter.')


# --- checking ---

def _tidy(text: str) -> str:
    """Remove invisible and control characters (which would draw nothing, or
    an empty box), and turn line breaks and extra spaces into single spaces."""
    visible = "".join(ch for ch in text if not unicodedata.category(ch).startswith("C"))
    return " ".join(visible.split())


def check_texts(items: list[TextItem], video_seconds: float) -> list[TextItem]:
    """Tidy and check the text items. Returns cleaned items; raises ValueError
    with a message for the user if one can't be shown."""
    if len(items) > MAX_TEXT_ITEMS:
        raise ValueError(f"You can add up to {MAX_TEXT_ITEMS} texts.")
    cleaned = []
    for item in items:
        words = _tidy(item.text)
        if not words:
            raise ValueError("A text is empty. Please type some words or remove it.")
        if len(words) > MAX_TEXT_CHARS:
            raise ValueError(f"Each text can be up to {MAX_TEXT_CHARS} characters.")
        if item.style not in STYLES:
            raise ValueError(f"Text styles can only be: {', '.join(STYLES)}.")
        if not math.isfinite(item.start) or (item.end is not None and math.isnan(item.end)):
            raise ValueError(f'The times for "{words[:30]}" must be numbers of seconds.')
        if item.start < 0 or item.start >= video_seconds:
            raise ValueError(
                f'"{words[:30]}" starts after the video ends. The video is '
                f"{video_seconds:.1f} seconds long."
            )
        end = video_seconds if item.end is None else min(item.end, video_seconds)
        if end <= item.start:
            raise ValueError(f'"{words[:30]}" must end after it starts.')
        layout(words, STYLES[item.style])  # raises if too long to fit
        cleaned.append(TextItem(text=words, style=item.style, start=item.start, end=end))
    return cleaned


# --- FFmpeg filters ---

@dataclass
class _Line:
    file: str  # name of the small file holding this line's words
    words: str
    size: int
    top: float  # where the top of the line's letters goes


def _placed_lines(item: TextItem, index: int) -> tuple[Style, list[_Line]]:
    style = STYLES[item.style]
    size, lines = layout(item.text, style)
    step = size * 1.25 + (2 * style.padding if style.line_box else 0)  # line to line
    block = len(lines) * step  # height of all the lines together
    if style.place == "top":
        first = SAFE_TOP
    elif style.place == "bottom":
        first = SAFE_BOTTOM - block
    else:
        first = (1920 - block) / 2
    padding = style.padding if style.line_box else 0
    return style, [
        _Line(f"text{index}_{j}.txt", words, size, first + j * step + padding)
        for j, words in enumerate(lines)
    ]


def _all_lines(items: list[TextItem]) -> Iterator[tuple[TextItem, Style, list[_Line]]]:
    for i, item in enumerate(items):
        style, lines = _placed_lines(item, i)
        yield item, style, lines


def text_files(items: list[TextItem]) -> dict[str, str]:
    """The small files FFmpeg reads the words from: {file name: words}."""
    return {line.file: line.words for _, _, lines in _all_lines(items) for line in lines}


def text_filters(items: list[TextItem]) -> list[str]:
    """FFmpeg filters that draw these (already checked) items. FFmpeg must run
    in a folder holding font.ttf and the files from text_files()."""
    filters = []
    for item, style, lines in _all_lines(items):
        when = f"enable='between(t,{item.start:.3f},{item.end:.3f})'"
        if style.bar:
            # One bar across the safe area, behind all the lines.
            top = lines[0].top - style.padding
            height = lines[-1].top + lines[-1].size * 1.25 + style.padding - top
            filters.append(
                f"drawbox=x={SAFE_LEFT_RIGHT}:y={top:.0f}:w={SAFE_WIDTH}:h={height:.0f}:"
                f"color={style.bar}:t=fill:{when}"
            )
        for line in lines:
            parts = [
                "drawtext=fontfile=font.ttf",
                f"textfile={line.file}",
                "expansion=none",  # show % signs as typed
                f"fontsize={line.size}",
                f"fontcolor={style.color}",
                "x=(w-text_w)/2",
                f"y={line.top:.0f}",
                when,
            ]
            if style.outline:
                parts += [f"borderw={style.outline}", "bordercolor=black"]
            if style.line_box:
                parts += ["box=1", f"boxcolor={style.line_box}", f"boxborderw={style.padding}"]
            filters.append(":".join(parts))
    return filters
