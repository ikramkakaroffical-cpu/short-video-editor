"""Where the app keeps its files.

The same paths are used with Docker and without it: in Docker the project
lives at /app, so data/ is /app/data, which is mounted from the user's PC.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# DATA_DIR can be overridden (used by tests); normally it is <project>/data.
DATA_DIR = Path(os.environ.get("DATA_DIR", PROJECT_ROOT / "data"))
KEY_FILE = DATA_DIR / "api_key.json"
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"
# The speech model for captions is downloaded here the first time (inside
# data/, so with Docker it is kept after a restart instead of downloaded again).
MODELS_DIR = DATA_DIR / "models"

# Upload limits. Clips and pictures together may not go over MAX_CLIP_SECONDS
# (the finished video is meant to be about one minute). Music does not count.
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
MAX_CLIP_SECONDS = 90.0

# The statically built Next.js frontend (created by `npm run build`).
FRONTEND_DIR = PROJECT_ROOT / "frontend" / "out"
