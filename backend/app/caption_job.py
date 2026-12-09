"""Finds the captions for the current clips in the background, so the page can
show what is happening (downloading the model the first time, then listening).

Steps: make the joined sound of the clips (same timing as the finished
video), turn the speech into words on this PC, and group them into captions.
The user then reads and corrects the captions before the video is made.
"""

import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app import captions
from app.captions import Caption, group_words
from app.jobs import JobRunner
from app.pieces import Piece
from app.render import Clip, render_audio

logger = logging.getLogger("uvicorn.error")

DOWNLOADING_MESSAGE = (
    f"Downloading the speech model (about {captions.MODEL_DOWNLOAD_MB} MB). "
    "This happens only the first time, please wait…"
)
NO_SPEECH_MESSAGE = "We couldn't hear any speech in your video, so no captions were added."
FAILED_MESSAGE = "Finding the words didn't work. Please try again."
DOWNLOAD_FAILED_MESSAGE = (
    "The speech model couldn't be downloaded. Please check your internet connection "
    "and try again."
)

# listen(sound file, report progress) -> (language, words). Tests pass a pretend one.
Listener = Callable[[Path, Callable[[float], None]], tuple[str | None, list[captions.Word]]]


class CaptionJob(BaseModel):
    state: Literal["idle", "preparing", "listening", "done", "no_speech", "failed"] = "idle"
    progress: float = 0.0  # 0 to 1, while listening
    message: str | None = None  # shown to the user (download note, no speech, failure)
    language: str | None = None  # language code heard, e.g. "en"
    captions: list[Caption] = []
    # The pieces of clips and transitions these captions were found for, so the
    # page can tell when they no longer match (even after a page refresh).
    clips: list[str] = []  # each piece's clip id, in order
    pieces: list[Piece] = []
    transitions: list[str] = []


class CaptionFinder(JobRunner):
    BUSY_STATES = ("preparing", "listening")

    def __init__(self, listener: Listener | None = None):
        super().__init__(CaptionJob())
        self._listen = listener or captions.listen

    def start(self, pieces: list[Piece], clips: list[Clip], transitions: list[str]) -> bool:
        """Start finding captions for the checked `pieces` (`clips`: what to join).
        Returns False if already busy."""
        first = CaptionJob(
            state="preparing", clips=[p.clip for p in pieces], pieces=pieces,
            transitions=transitions,
        )
        return self._begin(first, self._find, clips, transitions)

    # --- helpers ---

    def _find(self, clips: list[Clip], transitions: list[str]) -> None:
        first_time = not captions.model_is_downloaded()
        if first_time:
            self._update(message=DOWNLOADING_MESSAGE)
        try:
            with tempfile.TemporaryDirectory() as folder:
                sound = Path(folder) / "sound.wav"
                render_audio(clips, transitions, sound)

                def on_progress(fraction: float) -> None:
                    self._update(state="listening", progress=fraction, message=None)

                language, words = self._listen(sound, on_progress)
            if words:
                self._update(
                    state="done", progress=1.0, message=None,
                    language=language, captions=group_words(words),
                )
            else:
                self._update(state="no_speech", progress=1.0, message=NO_SPEECH_MESSAGE)
        except Exception:
            # Any problem ends as "failed" (never stuck); details go to the log.
            logger.exception("Finding the captions failed")
            downloading = first_time and not captions.model_is_downloaded()
            self._update(
                state="failed", progress=0.0,
                message=DOWNLOAD_FAILED_MESSAGE if downloading else FAILED_MESSAGE,
            )
