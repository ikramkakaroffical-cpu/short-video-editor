"""The backend: a small API for the page, and the built page itself."""

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import key_check
from app.config import FRONTEND_DIR, KEY_FILE
from app.ffmpeg_check import FFMPEG_MISSING_MESSAGE, ffmpeg_available
from app.key_store import KeyStore, mask_key

logger = logging.getLogger("uvicorn.error")


class KeyIn(BaseModel):
    key: str


class Status(BaseModel):
    ffmpeg_found: bool
    ffmpeg_message: str | None  # shown on the page when FFmpeg is missing
    has_key: bool
    key_hint: str | None


# A Claude API key is one unbroken run of visible characters: no spaces or line breaks.
KEY_PATTERN = re.compile(r"[\x21-\x7e]+")
BAD_KEY_MESSAGE = (
    "This doesn't look like a Claude API key. Please copy it again: "
    "it should have no spaces or line breaks."
)


def create_app(key_store: KeyStore | None = None, frontend_dir: Path = FRONTEND_DIR) -> FastAPI:
    store = key_store or KeyStore(KEY_FILE)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ffmpeg_found = ffmpeg_available()
        if not app.state.ffmpeg_found:
            logger.warning(FFMPEG_MISSING_MESSAGE)
        yield

    app = FastAPI(title="Short Video Editor", lifespan=lifespan)

    def current_status() -> Status:
        key = store.load()
        return Status(
            ffmpeg_found=app.state.ffmpeg_found,
            ffmpeg_message=None if app.state.ffmpeg_found else FFMPEG_MISSING_MESSAGE,
            has_key=key is not None,
            key_hint=mask_key(key) if key else None,
        )

    @app.get("/api/status")
    def get_status() -> Status:
        return current_status()

    @app.post("/api/key")
    def save_key(body: KeyIn) -> Status:
        key = body.key.strip()
        if not key:
            raise HTTPException(400, "Please paste your Claude API key.")
        if not KEY_PATTERN.fullmatch(key):
            raise HTTPException(400, BAD_KEY_MESSAGE)
        try:
            key_check.check_key(key)
        except key_check.KeyCheckError as error:
            raise HTTPException(error.status_code, str(error)) from None
        store.save(key)
        return current_status()

    @app.delete("/api/key", status_code=204)
    def delete_key() -> Response:
        store.delete()
        return Response(status_code=204)

    # The page itself. Mounted last so the /api routes above take priority.
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    else:

        @app.get("/", response_class=PlainTextResponse)
        def frontend_missing() -> str:
            return "The page has not been built yet. Start the app with a script in scripts/."

    return app


app = create_app()
