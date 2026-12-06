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

# The statically built Next.js frontend (created by `npm run build`).
FRONTEND_DIR = PROJECT_ROOT / "frontend" / "out"
