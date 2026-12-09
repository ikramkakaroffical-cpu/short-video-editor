"""Keeps the user's uploaded files in data/uploads/.

Each upload is stored as three files with the same random id:
    abc123def456.mp4         the file itself
    abc123def456.json        its details (original name, kind, length, size)
    abc123def456.thumb.jpg   a small preview picture (not for music)
    abc123def456.summary.json  what happens in it, for the chat (clips and
                               pictures, once the app has looked at it)
The original file name is only kept for showing; it is never used as a path.

The order the user chose is kept in order.txt (one id per line). Files not in
it (new uploads, or if it is missing or damaged) go after, oldest first.
"""

# Read type hints lazily: UploadStore has a method named "list", which would
# otherwise hide Python's own list type in the hints written after it.
from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import BinaryIO

from pydantic import BaseModel

from app.media import make_thumbnail

ID_PATTERN = re.compile(r"[0-9a-f]{12}")


class Upload(BaseModel):
    id: str
    name: str
    kind: str  # "video", "picture" or "music"
    seconds: float
    size: int
    has_thumbnail: bool
    # Whether the chat knows what happens in it (filled in for the page, not saved
    # here): "waiting", "watching", "done" or "failed"; None for music.
    summary_state: str | None = None
    summary: str | None = None  # one sentence about the clip, once done
    summary_message: str | None = None  # why looking at it failed


def clip_seconds(files: list[Upload]) -> float:
    """Total length of clips and pictures (music does not count)."""
    return sum(f.seconds for f in files if f.kind != "music")


class UploadStore:
    def __init__(self, folder: Path):
        self.folder = folder

    def new_temp_path(self) -> Path:
        """Where an incoming file is written before it has been checked."""
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder / f"{uuid.uuid4().hex[:12]}.part"

    def receive(self, source: BinaryIO) -> Path:
        """Write an incoming upload to a temporary file and return its path."""
        temp_path = self.new_temp_path()
        try:
            with temp_path.open("wb") as out:
                shutil.copyfileobj(source, out, length=1024 * 1024)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
        return temp_path

    def remove_partial_files(self) -> None:
        """Clean up uploads that were cut off, e.g. if the app was closed mid-upload."""
        for path in self.folder.glob("*.part"):
            path.unlink(missing_ok=True)

    def add(self, temp_path: Path, name: str, kind: str, seconds: float) -> Upload:
        """Keep a checked file and save its details and preview.
        If any step fails, every piece is removed again so nothing is left over."""
        upload_id = temp_path.stem
        media_path = self.folder / f"{upload_id}{Path(name).suffix.lower()}"
        try:
            temp_path.replace(media_path)
            has_thumbnail = make_thumbnail(media_path, self._thumbnail(upload_id), kind, seconds)
            details = {
                "id": upload_id,
                "name": Path(name).name[:200],
                "kind": kind,
                "seconds": round(seconds, 2),
                "size": media_path.stat().st_size,
                "has_thumbnail": has_thumbnail,
                "file": media_path.name,
                "added": time.time(),
            }
            self._details(upload_id).write_text(json.dumps(details), encoding="utf-8")
        except Exception:
            for path in (media_path, self._thumbnail(upload_id), self._details(upload_id)):
                path.unlink(missing_ok=True)
            raise
        return Upload(**details)

    def list(self) -> list[Upload]:
        """All uploads in the user's order. Broken or half-deleted entries are skipped."""
        entries = []
        for path in self.folder.glob("*.json"):
            if path.name.endswith(".summary.json"):
                continue  # what happens in a clip, not a file's details
            details = self._read(path)
            if details and (self.folder / details["file"]).is_file():
                entries.append(details)
        rank = {upload_id: i for i, upload_id in enumerate(self._read_order())}
        entries.sort(key=lambda d: (rank.get(d["id"], len(rank)), d["added"]))
        return [Upload(**d) for d in entries]

    def set_order(self, ids: list[str]) -> None:
        """Save a new order. It must name every upload exactly once."""
        if sorted(ids) != sorted(u.id for u in self.list()):
            raise ValueError("the new order must list every file exactly once")
        temp = self._order_file().with_suffix(".tmp")
        temp.write_text("\n".join(ids), encoding="utf-8")
        temp.replace(self._order_file())

    def media_path(self, upload_id: str) -> Path | None:
        """Where an upload's file is on disk, or None if there is no such upload."""
        details = self._valid_details(upload_id)
        return self.folder / details["file"] if details else None

    def clip_seconds(self) -> float:
        return clip_seconds(self.list())

    def delete(self, upload_id: str) -> bool:
        details = self._valid_details(upload_id)
        if not details:
            return False
        (self.folder / details["file"]).unlink(missing_ok=True)
        self._thumbnail(upload_id).unlink(missing_ok=True)
        self._summary(upload_id).unlink(missing_ok=True)
        self._details(upload_id).unlink(missing_ok=True)
        return True

    def get(self, upload_id: str) -> Upload | None:
        details = self._valid_details(upload_id)
        return Upload(**details) if details and (self.folder / details["file"]).is_file() else None

    def save_summary(self, upload_id: str, text: str) -> bool:
        """Keep what happens in an upload (JSON text). False if the upload is gone."""
        if self.get(upload_id) is None:
            return False
        temp = self._summary(upload_id).with_suffix(".tmp")
        temp.write_text(text, encoding="utf-8")
        for attempt in range(5):
            try:
                temp.replace(self._summary(upload_id))
                return True
            except PermissionError:
                # On Windows the old summary can't be replaced while the page is
                # reading it (a moment). Try again shortly.
                if attempt == 4:
                    temp.unlink(missing_ok=True)
                    raise
                time.sleep(0.1)
        return True

    def read_summary(self, upload_id: str) -> str | None:
        """The saved summary (JSON text), or None if there is none yet."""
        if not ID_PATTERN.fullmatch(upload_id):
            return None
        try:
            return self._summary(upload_id).read_text(encoding="utf-8")
        except OSError:
            return None

    def thumbnail_path(self, upload_id: str) -> Path | None:
        if not self._valid_details(upload_id):
            return None
        path = self._thumbnail(upload_id)
        return path if path.is_file() else None

    # --- helpers ---

    def _order_file(self) -> Path:
        return self.folder / "order.txt"

    def _read_order(self) -> list[str]:
        try:
            return self._order_file().read_text(encoding="utf-8").split()
        except (OSError, ValueError):
            return []

    def _details(self, upload_id: str) -> Path:
        return self.folder / f"{upload_id}.json"

    def _thumbnail(self, upload_id: str) -> Path:
        return self.folder / f"{upload_id}.thumb.jpg"

    def _summary(self, upload_id: str) -> Path:
        return self.folder / f"{upload_id}.summary.json"

    def _valid_details(self, upload_id: str) -> dict | None:
        # Only ids we created are accepted, so a request can never reach other paths.
        if not ID_PATTERN.fullmatch(upload_id):
            return None
        return self._read(self._details(upload_id))

    @staticmethod
    def _read(path: Path) -> dict | None:
        """Read a details file; None if it is missing, broken or unsafe."""
        try:
            details = json.loads(path.read_text(encoding="utf-8"))
            Upload(**details)  # check it has every field
            if Path(details["file"]).name != details["file"]:
                raise ValueError("file must be a plain name inside the uploads folder")
        except (OSError, ValueError, TypeError, KeyError):
            return None
        return details
