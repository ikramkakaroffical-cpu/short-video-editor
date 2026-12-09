"""Makes one video at a time in the background, so the page can show progress.

Finished videos are saved in data/outputs/ as video-<date>-<time>.mp4.
While a video is being made it is written to a ".part" file first, so a
half-made video never looks finished.
"""

import logging
import re
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.jobs import JobRunner
from app.render import DEFAULT_QUALITY, Clip, Music, render
from app.text import TextItem

logger = logging.getLogger("uvicorn.error")

STAMP = re.compile(r"\d{8}-\d{6}")  # e.g. 20261206-153012
VIDEO_NAME = re.compile(r"video-\d{8}-\d{6}(-\d+)?\.mp4")

FAILED_MESSAGE = (
    "The video couldn't be made. Try again, or remove a clip that might be damaged."
)


class VideoJob(BaseModel):
    state: Literal["idle", "running", "done", "failed"] = "idle"
    progress: float = 0.0  # 0 to 1
    video: str | None = None  # file name of the finished video
    message: str | None = None  # shown to the user if it failed


class VideoMaker(JobRunner):
    BUSY_STATES = ("running",)

    def __init__(self, folder: Path):
        super().__init__(VideoJob())
        self.folder = folder

    def start(
        self,
        clips: list[Clip],
        transitions: list[str],
        stamp: str | None = None,
        texts: Sequence[TextItem] = (),
        music: Music | None = None,
        quality: str = DEFAULT_QUALITY,
    ) -> bool:
        """Start making a video. Returns False if one is already being made.
        `stamp` (like 20261206-153012) names the video after the user's own
        clock; without it, this computer's clock is used. `texts` must already
        be checked (text.check_texts)."""
        if self.is_running():
            return False
        name = self._new_name(stamp if stamp and STAMP.fullmatch(stamp) else None)
        return self._begin(
            VideoJob(state="running"), self._make, clips, transitions, texts, music, quality,
            name
        )

    def video_path(self, name: str) -> Path | None:
        """A finished video's path. Only names this app creates are accepted."""
        if not VIDEO_NAME.fullmatch(name):
            return None
        path = self.folder / name
        return path if path.is_file() else None

    def remove_partial_files(self) -> None:
        for path in self.folder.glob("*.part"):
            path.unlink(missing_ok=True)

    # --- helpers ---

    def _make(
        self,
        clips: list[Clip],
        transitions: list[str],
        texts: Sequence[TextItem],
        music: Music | None,
        quality: str,
        name: str,
    ) -> None:
        partial = self.folder / f"{name}.part"
        try:
            render(
                clips, transitions, partial,
                lambda fraction: self._update(progress=fraction),
                texts=texts,
                music=music,
                quality=quality,
            )
            partial.replace(self.folder / name)
            self._update(state="done", progress=1.0, video=name)
        except Exception:
            # Any problem at all ends the job as "failed", so it can never stay
            # stuck on "running". The details go to the log, not to the page.
            logger.exception("Making the video failed")
            partial.unlink(missing_ok=True)
            self._update(state="failed", progress=0.0, message=FAILED_MESSAGE)

    def _new_name(self, stamp: str | None) -> str:
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = stamp or time.strftime("%Y%m%d-%H%M%S")
        name, number = f"video-{stamp}.mp4", 1
        while (self.folder / name).exists():
            number += 1
            name = f"video-{stamp}-{number}.mp4"
        return name
