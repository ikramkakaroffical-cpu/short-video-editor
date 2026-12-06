"""Keeps the user's uploaded files in data/uploads/.

Each upload is stored as three files with the same random id:
    abc123def456.mp4         the file itself
    abc123def456.json        its details (original name, kind, length, size)
    abc123def456.thumb.jpg   a small preview picture (not for music)
The original file name is only kept for showing; it is never used as a path.
"""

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
        """All uploads, oldest first. Broken or half-deleted entries are skipped."""
        entries = []
        for path in self.folder.glob("*.json"):
            details = self._read(path)
            if details and (self.folder / details["file"]).is_file():
                entries.append(details)
        entries.sort(key=lambda d: d["added"])
        return [Upload(**d) for d in entries]

    def clip_seconds(self) -> float:
        return clip_seconds(self.list())

    def delete(self, upload_id: str) -> bool:
        details = self._valid_details(upload_id)
        if not details:
            return False
        (self.folder / details["file"]).unlink(missing_ok=True)
        self._thumbnail(upload_id).unlink(missing_ok=True)
        self._details(upload_id).unlink(missing_ok=True)
        return True

    def thumbnail_path(self, upload_id: str) -> Path | None:
        if not self._valid_details(upload_id):
            return None
        path = self._thumbnail(upload_id)
        return path if path.is_file() else None

    # --- helpers ---

    def _details(self, upload_id: str) -> Path:
        return self.folder / f"{upload_id}.json"

    def _thumbnail(self, upload_id: str) -> Path:
        return self.folder / f"{upload_id}.thumb.jpg"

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
