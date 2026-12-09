"""Looks at each uploaded clip and picture once, in the background, so the chat
knows what happens in it (see clip_summary.py).

One clip at a time, in upload order. Uploading never waits for it. If the app
is closed before a clip was looked at, it is looked at on the next start.
"""

import logging
import tempfile
import threading
from pathlib import Path

from pydantic import ValidationError

from app import captions
from app.caption_job import DOWNLOAD_FAILED_MESSAGE, DOWNLOADING_MESSAGE
from app.chat import ChatError
from app.clip_summary import (
    FAILED_MESSAGE, PICTURES_VERSION, ClipSummary, Listener, Summarizer, ask_claude_to_summarize,
    finished_summary, sound_for_listening, speech_lines, take_frames,
)
from app.key_store import KeyStore
from app.media import has_audio
from app.uploads import UploadStore

logger = logging.getLogger("uvicorn.error")

NO_KEY_MESSAGE = "Please add your Claude API key first."

# The real speech model, by this name so tests can block it in one place.
listen_on_pc = captions.listen
TRY_AGAIN_MESSAGE = f"{FAILED_MESSAGE} Please try again."


class ClipWatcher:
    def __init__(
        self, store: UploadStore, key_store: KeyStore,
        summarizer: Summarizer | None = None, listener: Listener | None = None,
    ):
        self._store = store
        self._keys = key_store
        self._summarize = summarizer
        self._listen = listener
        self._lock = threading.Condition()
        self._queue: list[str] = []
        self._current: str | None = None
        self._message: str | None = None  # e.g. the speech model is downloading
        self._thread: threading.Thread | None = None
        # Held while a clip's file is being read, and by "delete", so a file is
        # never deleted while FFmpeg reads it (Windows can't do that).
        self.reading = threading.Lock()

    def add(self, upload_id: str) -> None:
        """Look at this upload soon (again, if it was looked at before)."""
        with self._lock:
            if upload_id != self._current and upload_id not in self._queue:
                self._queue.append(upload_id)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()
            self._lock.notify()

    def resume(self) -> None:
        """Look at every clip and picture that has no summary yet (e.g. uploaded
        before the app was closed, or before this app could look at clips), or
        one made with fewer pictures than the app takes now (PICTURES_VERSION)."""
        for upload in self._store.list():
            if upload.kind == "music":
                continue
            summary = self.summary(upload.id)  # None: none yet, or damaged
            if summary is None:
                self.add(upload.id)
            elif summary.pictures_version < PICTURES_VERSION:
                # Made with fewer pictures: look again. A picture upload is always
                # one picture, so a finished one is kept.
                if not (upload.kind == "picture" and summary.state == "done"):
                    self.add(upload.id)

    def forget(self, upload_id: str) -> None:
        """Don't look at this upload (it is being deleted)."""
        with self._lock:
            if upload_id in self._queue:
                self._queue.remove(upload_id)

    def state(self, upload_id: str) -> str | None:
        """"watching" now, "waiting" in line, or None."""
        with self._lock:
            if upload_id == self._current:
                return "watching"
            return "waiting" if upload_id in self._queue else None

    def message(self) -> str | None:
        with self._lock:
            return self._message

    def is_idle(self) -> bool:
        with self._lock:
            return self._current is None and not self._queue

    def summary(self, upload_id: str) -> ClipSummary | None:
        """The saved summary, or None if there is none (or it is damaged)."""
        text = self._store.read_summary(upload_id)
        if text is None:
            return None
        try:
            return ClipSummary.model_validate_json(text)
        except ValidationError:
            return None

    # --- helpers ---

    def _set_message(self, message: str | None) -> None:
        with self._lock:
            self._message = message

    def _run(self) -> None:
        while True:
            with self._lock:
                while not self._queue:
                    self._lock.wait()
                self._current = self._queue.pop(0)
                upload_id = self._current
            try:
                self._look(upload_id)
            except Exception:  # never let the background worker stop
                logger.exception("Looking at a clip failed")
            finally:
                with self._lock:
                    self._current = None
                    self._message = None

    def _look(self, upload_id: str) -> None:
        upload = self._store.get(upload_id)
        if upload is None or upload.kind == "music":
            return
        try:
            # No key: say so at once, before any listening (or a model download).
            key = self._keys.load()
            if key is None:
                raise ChatError(NO_KEY_MESSAGE, 400)
            with tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)
                with self.reading:
                    path = self._store.media_path(upload_id)
                    if path is None:
                        return  # deleted while waiting
                    frames = take_frames(path, upload.kind, upload.seconds, folder)
                    sound = None
                    if upload.kind == "video" and has_audio(path):
                        sound = folder / "sound.wav"
                        sound_for_listening(path, upload.seconds, sound)
                speech = self._hear(sound) if sound else []
            summarize = self._summarize or ask_claude_to_summarize
            answer = summarize(key, frames, speech, upload.kind, upload.seconds)
            summary = finished_summary(answer, speech, upload.seconds)
        except ChatError as error:
            summary = ClipSummary(state="failed", message=str(error))
        except _DownloadFailed:
            summary = ClipSummary(state="failed", message=DOWNLOAD_FAILED_MESSAGE)
        except Exception:
            logger.exception("Looking at a clip failed")
            summary = ClipSummary(state="failed", message=TRY_AGAIN_MESSAGE)
        if summary.state == "failed":
            older = self.summary(upload_id)
            if older is not None and older.state == "done":
                # Looking again (with more pictures) failed, e.g. offline or no key:
                # keep the summary the chat already has; it is tried again next start.
                return
        summary.pictures_version = PICTURES_VERSION  # failures too: Try again remakes them
        with self.reading:  # saved only if the upload wasn't deleted meanwhile
            try:
                self._store.save_summary(upload_id, summary.model_dump_json())
            except OSError:
                # Rare (e.g. the disk is full). Save a short failure instead, so
                # the page offers Try again rather than showing nothing.
                logger.exception("Saving what the chat saw in a clip failed")
                failed = ClipSummary(state="failed", message=TRY_AGAIN_MESSAGE,
                                     pictures_version=PICTURES_VERSION)
                try:
                    self._store.save_summary(upload_id, failed.model_dump_json())
                except OSError:
                    pass  # looked at again the next time the app starts

    def _hear(self, sound: Path):
        """The words said, found on this PC. The first time, the speech model is
        downloaded (the page says so)."""
        first_time = not captions.model_is_downloaded()
        if first_time:
            self._set_message(DOWNLOADING_MESSAGE)
        try:
            _, words = (self._listen or listen_on_pc)(sound, lambda fraction: None)
        except Exception:
            if first_time and not captions.model_is_downloaded():
                logger.exception("Downloading the speech model failed")
                raise _DownloadFailed from None
            raise
        finally:
            self._set_message(None)
        return speech_lines(words)


class _DownloadFailed(Exception):
    pass
