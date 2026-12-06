"""Saves the user's Claude API key on their own PC, in the data/ folder.

The key is never logged and never sent back to the browser in full.
"""

import json
import os
from pathlib import Path


class KeyStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> str | None:
        """Return the saved key, or None if there is no usable saved key."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Missing, locked or unreadable file, or not valid JSON: treat as no key.
            return None
        key = data.get("api_key") if isinstance(data, dict) else None
        return key if isinstance(key, str) and key else None

    def save(self, key: str) -> None:
        """Save the key, replacing any old one in a single step."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"api_key": key}), encoding="utf-8")
        try:
            os.chmod(temp, 0o600)  # owner-only on Mac/Linux; ignored on Windows
        except OSError:
            pass
        temp.replace(self.path)

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)


def mask_key(key: str) -> str:
    """A safe hint to show the user which key is saved, e.g. '…a1B2'."""
    return "…" + key[-4:]
