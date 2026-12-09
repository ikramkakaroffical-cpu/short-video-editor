"""Pieces of clips: the edit plan says which part of which clip to use, in
order, and how fast.

One piece = a clip (or picture), from when to when inside it (seconds of the
clip itself), and a speed (0.5 = slow motion, 2 = twice as fast). This one idea
covers every cut:
  - trim the start or end: one piece from 3 s to the end;
  - remove a middle part: two pieces of the same clip, before and after it;
  - split and reuse: pieces of one clip in different places;
  - speed up or slow down: a speed per piece.
Each piece also says how it fills the tall screen: "fit" (whole picture, black
bars) or "fill" (zoomed in, the extra cut off), and when filling which part
stays in view (left, centre or right).
A picture is a still clip of PICTURE_SECONDS: a piece of it shows it for
(end - start) seconds, and its speed is always 1.

The backend checks every piece here before FFmpeg runs.
"""

import math

from pydantic import BaseModel

from app.config import MAX_CLIP_SECONDS
from app.media import PICTURE_SECONDS
from app.render import DEFAULT_FIT, DEFAULT_KEEP, FITS, KEEPS
from app.uploads import Upload

MIN_SPEED, MAX_SPEED = 0.25, 4.0
# The speeds the page offers in its menu (the chat may use any speed in range).
SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
MAX_PIECES = 30
MIN_PIECE_SECONDS = 0.2  # shortest a piece may last in the finished video
# The finished video may be at most this long (slow motion can stretch clips).
MAX_VIDEO_SECONDS = MAX_CLIP_SECONDS
# A time a hair past the end of a clip (from rounding) is taken as the end.
END_SLACK = 0.05

CLIP_MISSING_MESSAGE = "One of the clips was not found. Please refresh the page and try again."


class Piece(BaseModel):
    clip: str  # a clip or picture id
    start: float = 0.0  # seconds inside the clip
    end: float | None = None  # seconds inside the clip; None = until the clip ends
    speed: float = 1.0
    fit: str = DEFAULT_FIT  # "fit" or "fill"
    keep: str = DEFAULT_KEEP  # "left", "centre" or "right" (when filling)


def clip_length(upload: Upload) -> float:
    """How long a piece of this upload can be (a picture is a still clip)."""
    return PICTURE_SECONDS if upload.kind == "picture" else upload.seconds


def piece_seconds(piece: Piece) -> float:
    """How long a checked piece lasts in the finished video."""
    return (piece.end - piece.start) / piece.speed


def whole_clips(clip_ids: list[str]) -> list[Piece]:
    """One piece per clip: each whole clip, at normal speed."""
    return [Piece(clip=i) for i in clip_ids]


def seconds_text(seconds: float) -> str:
    """12.0 -> '12 s', 3.25 -> '3.25 s'"""
    return f"{round(seconds, 2):g} s"


def minutes(seconds: float) -> str:
    """90.4 -> '1:30'"""
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def check_pieces(pieces: list[Piece], uploads: dict[str, Upload]) -> list[Piece]:
    """Check every piece against its clip (`uploads`: id -> clip or picture).
    Returns the pieces with every end filled in and kept inside its clip.
    Raises ValueError with a message for the user if a piece can't be made."""
    if not pieces:
        raise ValueError("Please upload at least one clip or picture first.")
    if len(pieces) > MAX_PIECES:
        raise ValueError(f"A video can have at most {MAX_PIECES} pieces. Please use fewer.")

    checked = []
    for number, piece in enumerate(pieces, start=1):
        upload = uploads.get(piece.clip)
        if upload is None or upload.kind not in ("video", "picture"):
            raise ValueError(CLIP_MISSING_MESSAGE)
        shown = "".join(ch for ch in upload.name if ch.isprintable())[:60]
        name = f'Piece {number} ("{shown}")'
        length = clip_length(upload)
        end = length if piece.end is None else piece.end
        speed = 1.0 if upload.kind == "picture" else piece.speed
        if not all(math.isfinite(x) for x in (piece.start, end, speed)):
            raise ValueError(f"{name}: times and speed must be numbers.")
        if piece.start < 0:
            raise ValueError(f"{name}: it can't start before 0 s.")
        if piece.start >= length:
            raise ValueError(
                f"{name}: it starts at {seconds_text(piece.start)}, but the clip is only "
                f"{seconds_text(length)} long."
            )
        if end <= piece.start:
            raise ValueError(f"{name}: the end must be after the start.")
        if end > length + END_SLACK:
            raise ValueError(
                f"{name}: it ends at {seconds_text(end)}, but the clip is only "
                f"{seconds_text(length)} long."
            )
        if not MIN_SPEED <= speed <= MAX_SPEED:
            raise ValueError(
                f"{name}: the speed must be between {MIN_SPEED:g}x (slow motion) "
                f"and {MAX_SPEED:g}x (fast)."
            )
        if piece.fit not in FITS:
            raise ValueError(f'{name}: choose "fit" (black bars) or "fill" (zoomed in).')
        if piece.keep not in KEEPS:
            raise ValueError(f"{name}: the part to keep in view must be left, centre or right.")
        done = Piece(clip=piece.clip, start=piece.start, end=min(end, length), speed=speed,
                     fit=piece.fit, keep=piece.keep)
        if piece_seconds(done) < MIN_PIECE_SECONDS:
            raise ValueError(f"{name}: it is too short. Each piece must last at least "
                             f"{seconds_text(MIN_PIECE_SECONDS)}.")
        checked.append(done)
    return checked


def check_video_length(seconds: float) -> None:
    """Raise ValueError if the finished video would be too long."""
    if seconds > MAX_VIDEO_SECONDS + END_SLACK:
        raise ValueError(
            f"These pieces would make your video {minutes(seconds)} long. "
            f"The limit is {minutes(MAX_VIDEO_SECONDS)}. Cut some pieces or speed them up."
        )
