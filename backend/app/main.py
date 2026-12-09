"""The backend: a small API for the page, and the built page itself."""

import hashlib
import logging
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import key_check
from app.caption_job import CaptionFinder, CaptionJob
from app.chat import (
    MAX_HISTORY, MAX_MESSAGE_CHARS, Action, ChatError, ChatTurn, CurrentSettings, Planner,
    ask_claude, build_system_prompt,
)
from app.captions import Caption, check_captions
from app.clip_summary import describe
from app.clip_watcher import ClipWatcher
from app.config import (
    FRONTEND_DIR, KEY_FILE, MAX_CLIP_SECONDS, MAX_UPLOAD_BYTES, OUTPUTS_DIR, UPLOADS_DIR,
)
from app.ffmpeg_check import FFMPEG_MISSING_MESSAGE, ffmpeg_available
from app.key_store import KeyStore, mask_key
from app.media import ACCEPTED_EXTENSIONS, MediaError, has_audio, kind_for, media_seconds
from app.pieces import (
    CLIP_MISSING_MESSAGE, MAX_PIECES, MAX_VIDEO_SECONDS, SPEEDS, Piece,
    check_pieces, check_video_length, piece_seconds, whole_clips,
)
from app.render import (
    DEFAULT_MUSIC_LEVEL, DEFAULT_QUALITY, FITS, KEEPS, MUSIC_LEVELS, QUALITIES,
    TRANSITION_SECONDS, TRANSITIONS, Clip, Music, check_music_level, check_plan,
    total_seconds,
)
from app.text import MAX_TEXT_CHARS, MAX_TEXT_ITEMS, STYLES, TextItem, check_texts
from app.uploads import Upload, UploadStore, clip_seconds
from app.video_job import VideoJob, VideoMaker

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


class UploadList(BaseModel):
    files: list[Upload]
    clip_seconds: float  # clips + pictures so far (music does not count)
    max_clip_seconds: float
    # Sent so the page can warn about a wrong or too-big file before uploading.
    accepted_extensions: list[str]
    max_upload_bytes: int
    transitions: list[str]  # the transition styles the page can offer
    transition_seconds: float  # how long two clips overlap during a transition
    text_styles: list[str]  # the ready text styles
    max_text_chars: int
    max_text_items: int
    music_levels: list[str]  # how loud background music can be
    default_music_level: str
    speeds: list[float] = SPEEDS  # the speeds offered for a piece of a clip
    max_pieces: int = MAX_PIECES
    max_video_seconds: float = MAX_VIDEO_SECONDS  # the finished video's longest length
    fits: list[str] = FITS  # how a piece fills the screen: fit (black bars) or fill (zoom)
    keeps: list[str] = list(KEEPS)  # which part stays in view when filling
    qualities: list[str] = list(QUALITIES)  # file sizes: best, smaller, smallest
    default_quality: str = DEFAULT_QUALITY
    # While the app looks at a clip: a note for the user (e.g. the speech
    # model is downloading the first time), or None.
    watch_message: str | None = None


class NewOrder(BaseModel):
    ids: list[str]


class ClipPlan(BaseModel):
    """What to join: pieces of clips in order (which part of which clip, and how
    fast), and one transition for each join between two pieces. Instead of
    pieces, `clips` may list whole clips and pictures in order."""

    clips: list[str] = []
    pieces: list[Piece] | None = None  # used instead of `clips` when given
    transitions: list[str]


class CaptionPlan(BaseModel):
    """Captions from the voice (as found, then corrected by the user), and their style."""

    style: str
    lines: list[Caption]


class MusicPlan(BaseModel):
    """Background music: an uploaded music file, and how loud it is."""

    id: str
    volume: str = DEFAULT_MUSIC_LEVEL  # one of MUSIC_LEVELS


class EditPlan(ClipPlan):
    """What to make: the clips and transitions, any text to show on top, any
    captions, and any background music. The chat fills in the same settings."""

    texts: list[TextItem] = []
    captions: CaptionPlan | None = None
    music: MusicPlan | None = None
    quality: str = DEFAULT_QUALITY  # file size: best, smaller or smallest


class MakeVideoRequest(EditPlan):
    # The user's own date and time (like 20261206-153012), used in the video's
    # name. In Docker the backend's clock is UTC, so the page sends its own.
    local_time: str | None = None


class ChatRequest(BaseModel):
    messages: list[ChatTurn]  # the conversation so far; the last one is the user's new message
    current: CurrentSettings = CurrentSettings()


class ChatEdit(BaseModel):
    """Checked settings for the page to apply. None means "keep it as it is"."""

    clip_order: list[str] | None = None  # every clip and picture id, once
    # The pieces to use, checked, in order. [] means "whole clips again".
    pieces: list[Piece] | None = None
    transition: str | None = None
    texts: list[TextItem] | None = None
    music: MusicPlan | None = None
    remove_music: bool = False
    caption_style: str | None = None
    quality: str | None = None  # file size: best, smaller or smallest


class ChatReply(BaseModel):
    reply: str
    edit: ChatEdit | None  # None when nothing should change
    action: Action  # what the page does next
    note: str | None = None  # why something asked for could not be done


def full_order(asked: list[str] | None, clip_ids: list[str]) -> list[str] | None:
    """Claude's clip order made safe: unknown or repeated ids are dropped, and any
    clip it left out is added at the end, so a clip can never go missing."""
    if asked is None:
        return None
    order = list(dict.fromkeys(i for i in asked if i in clip_ids))
    return order + [i for i in clip_ids if i not in order]


BUSY_MESSAGE = "Your video is still being made. Please wait until it is finished."
LISTENING_MESSAGE = "The app is still finding the words. Please wait until it is finished."
MUSIC_MISSING_MESSAGE = (
    "The music file was not found. Please refresh the page and choose the music again."
)


UNSUPPORTED_MESSAGE = (
    "This kind of file isn't supported. Please use a video (MP4, MOV, WEBM, MKV), "
    "a picture (JPG, PNG, WEBP) or music (MP3, WAV, M4A)."
)
UNREADABLE_MESSAGE = (
    "This file couldn't be read. It may be damaged, or not really the kind of file "
    "its name says."
)


def minutes(seconds: float) -> str:
    """90.4 -> '1:30'"""
    whole = int(round(seconds))
    return f"{whole // 60}:{whole % 60:02d}"


def app_version(frontend_dir: Path) -> str:
    """A short fingerprint of the built page, so an open page can tell the app was
    updated. Made from the names of the page's code files: Next.js names each one
    after its contents, so they change with new code but not with a rebuild of
    the same code (index.html holds a random build id, so it can't be used: the
    local start scripts rebuild the page on every start)."""
    chunks = frontend_dir / "_next" / "static" / "chunks"
    names = sorted(p.name for p in chunks.rglob("*") if p.is_file()) if chunks.is_dir() else []
    if not names:
        return "dev"  # no built page (e.g. tests, or npm run dev)
    return hashlib.sha256("\n".join(names).encode()).hexdigest()[:12]


def too_big_message() -> str:
    return f"This file is too big. The limit is {MAX_UPLOAD_BYTES // 2**20} MB."


def create_app(
    key_store: KeyStore | None = None,
    upload_store: UploadStore | None = None,
    video_maker: VideoMaker | None = None,
    caption_finder: CaptionFinder | None = None,
    frontend_dir: Path = FRONTEND_DIR,
    planner: Planner = ask_claude,
    clip_watcher: ClipWatcher | None = None,
) -> FastAPI:
    store = key_store or KeyStore(KEY_FILE)
    uploads = upload_store or UploadStore(UPLOADS_DIR)
    # Looks at each clip once, so the chat knows what happens in it.
    watcher = clip_watcher or ClipWatcher(uploads, store)
    maker = video_maker or VideoMaker(OUTPUTS_DIR)
    finder = caption_finder or CaptionFinder()
    # Only one upload is checked and saved at a time, so two at once can't
    # both slip under the length limit.
    upload_lock = threading.Lock()
    # Starting a video and deleting a file never happen at the same moment.
    job_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ffmpeg_found = ffmpeg_available()
        if not app.state.ffmpeg_found:
            logger.warning(FFMPEG_MISSING_MESSAGE)
        uploads.remove_partial_files()
        maker.remove_partial_files()
        watcher.resume()  # clips not looked at yet (e.g. the app was closed)
        yield

    app = FastAPI(title="Short Video Editor", lifespan=lifespan)
    version = app_version(frontend_dir)

    @app.middleware("http")
    async def tell_the_page_the_version(request: Request, call_next):
        # Every answer says which build of the page belongs to this backend. A page
        # still open from before an update sees a different one and asks to reload.
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["X-App-Version"] = version
        return response

    @app.middleware("http")
    async def refuse_huge_uploads(request: Request, call_next):
        # Look at the size the browser announces, and refuse a too-big upload
        # before it is received, instead of after storing all of it.
        if request.method == "POST" and request.url.path == "/api/uploads":
            announced = request.headers.get("content-length", "")
            margin = 1024 * 1024  # room for the form wrapping around the file
            if announced.isdigit() and int(announced) > MAX_UPLOAD_BYTES + margin:
                return JSONResponse({"detail": too_big_message()}, status_code=413)
        return await call_next(request)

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

    def with_summary(upload: Upload) -> Upload:
        """The upload, with whether the chat knows what happens in it."""
        if upload.kind == "music":
            return upload
        state = watcher.state(upload.id)
        summary = None if state else watcher.summary(upload.id)
        if summary:
            state = summary.state
        return upload.model_copy(update=dict(
            summary_state=state,
            summary=summary.overview if summary and summary.state == "done" else None,
            summary_message=summary.message if summary else None,
        ))

    def upload_list() -> UploadList:
        files = [with_summary(f) for f in uploads.list()]
        return UploadList(
            files=files,
            clip_seconds=clip_seconds(files),
            max_clip_seconds=MAX_CLIP_SECONDS,
            accepted_extensions=ACCEPTED_EXTENSIONS,
            max_upload_bytes=MAX_UPLOAD_BYTES,
            transitions=TRANSITIONS,
            transition_seconds=TRANSITION_SECONDS,
            text_styles=list(STYLES),
            max_text_chars=MAX_TEXT_CHARS,
            max_text_items=MAX_TEXT_ITEMS,
            music_levels=list(MUSIC_LEVELS),
            default_music_level=DEFAULT_MUSIC_LEVEL,
            watch_message=watcher.message(),
        )

    @app.get("/api/uploads")
    def list_uploads() -> UploadList:
        return upload_list()

    @app.post("/api/uploads", status_code=201)
    def add_upload(file: UploadFile) -> Upload:
        name = file.filename or ""
        kind = kind_for(name)
        if kind is None:
            raise HTTPException(400, UNSUPPORTED_MESSAGE)
        if file.size is not None and file.size > MAX_UPLOAD_BYTES:
            raise HTTPException(413, too_big_message())

        temp_path = uploads.receive(file.file)
        try:
            try:
                seconds = media_seconds(temp_path, kind)
            except MediaError:
                raise HTTPException(400, UNREADABLE_MESSAGE) from None

            with upload_lock:
                if kind != "music":
                    total = uploads.clip_seconds() + seconds
                    if total > MAX_CLIP_SECONDS:
                        raise HTTPException(
                            400,
                            f"Adding this would make your clips {minutes(total)} long. "
                            f"The limit is {minutes(MAX_CLIP_SECONDS)}. "
                            "Remove a clip, or use a shorter one.",
                        )
                saved = uploads.add(temp_path, name, kind, seconds)
            if kind != "music":
                watcher.add(saved.id)  # in the background: the upload doesn't wait
            return with_summary(saved)
        finally:
            temp_path.unlink(missing_ok=True)  # only still there if the file was refused

    @app.put("/api/uploads/order")
    def reorder_uploads(body: NewOrder) -> UploadList:
        try:
            uploads.set_order(body.ids)
        except ValueError:
            raise HTTPException(
                400, "The file list has changed. Please refresh the page and try again."
            ) from None
        return upload_list()

    @app.delete("/api/uploads/{upload_id}", status_code=204)
    def delete_upload(upload_id: str) -> Response:
        with job_lock:
            # The file may be in use by FFmpeg (on Windows it can't be deleted then).
            if maker.is_running():
                raise HTTPException(409, BUSY_MESSAGE)
            if finder.is_running():
                raise HTTPException(409, LISTENING_MESSAGE)
            watcher.forget(upload_id)
            with watcher.reading:  # waits a moment if the app is reading this file
                deleted = uploads.delete(upload_id)
            if not deleted:
                raise HTTPException(404, "That file was not found. It may already be deleted.")
        return Response(status_code=204)

    @app.post("/api/uploads/{upload_id}/summary", status_code=202)
    def look_again(upload_id: str) -> UploadList:
        """Look at a clip or picture again (e.g. after it failed)."""
        upload = uploads.get(upload_id)
        if upload is None or upload.kind == "music":
            raise HTTPException(404, "That file was not found. It may already be deleted.")
        watcher.add(upload_id)
        return upload_list()

    @app.get("/api/uploads/{upload_id}/thumbnail")
    def upload_thumbnail(upload_id: str) -> FileResponse:
        path = uploads.thumbnail_path(upload_id)
        if path is None:
            raise HTTPException(404, "No preview for this file.")
        return FileResponse(path, media_type="image/jpeg")

    def find_upload(upload_id: str, kinds: set[str], missing_message: str) -> tuple[Upload, Path]:
        """The upload and its file on disk, if it exists and is one of `kinds`.
        Otherwise raises HTTPException(400, missing_message)."""
        upload = next((u for u in uploads.list() if u.id == upload_id), None)
        path = uploads.media_path(upload_id)
        if upload is None or upload.kind not in kinds or path is None:
            raise HTTPException(400, missing_message)
        return upload, path

    def pieces_to_clips(
        pieces: list[Piece], transitions: list[str], listen: bool = True,
    ) -> tuple[list[Piece], list[Clip]]:
        """Check the pieces (and the finished length) and find each clip on disk.
        Returns the checked pieces and what to join. With listen=False the files
        are not opened to see whether they have sound. Raises ValueError, or
        HTTPException(400) if a clip is gone."""
        check_plan(len(pieces), transitions)
        found = {u.id: u for u in uploads.list() if u.kind != "music"}
        checked = check_pieces(pieces, found)
        clips = []
        sound: dict[str, bool] = {}  # each clip is checked for sound once, however many pieces
        for piece in checked:
            upload, path = find_upload(piece.clip, {"video", "picture"}, CLIP_MISSING_MESSAGE)
            if piece.clip not in sound:
                sound[piece.clip] = listen and upload.kind == "video" and has_audio(path)
            clips.append(Clip(
                path=path,
                kind=upload.kind,
                seconds=piece_seconds(piece),
                has_audio=sound[piece.clip],
                start=piece.start,
                speed=piece.speed,
                fit=piece.fit,
                keep=piece.keep,
            ))
        check_video_length(total_seconds(clips, transitions))
        return checked, clips

    def load_clips(plan: ClipPlan) -> tuple[list[Piece], list[Clip]]:
        """Check the plan and look up each piece's clip on disk. Returns the checked
        pieces and what to join. Raises HTTPException if it's wrong."""
        pieces = plan.pieces if plan.pieces is not None else whole_clips(plan.clips)
        try:
            return pieces_to_clips(pieces, plan.transitions)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

    def load_music(choice: MusicPlan | None) -> Music | None:
        """Check the music choice and find the file. Raises HTTPException if it's wrong."""
        if choice is None:
            return None
        try:
            check_music_level(choice.volume)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None
        _, path = find_upload(choice.id, {"music"}, MUSIC_MISSING_MESSAGE)
        return Music(path=path, level=choice.volume)

    @app.get("/api/video")
    def video_status() -> VideoJob:
        """The video job. A finished video stays until the app restarts (so the
        page can still show it after a refresh), unless its file is gone."""
        job = maker.status()
        if job.state == "done" and (job.video is None or maker.video_path(job.video) is None):
            return VideoJob()
        return job

    @app.post("/api/video", status_code=202)
    def make_video(body: MakeVideoRequest) -> VideoJob:
        if body.quality not in QUALITIES:
            raise HTTPException(400, "Please choose a file size: Best, Smaller or Smallest.")
        with job_lock:  # so a file can't be deleted between checking and starting
            _, clips = load_clips(body)
            music = load_music(body.music)
            seconds = total_seconds(clips, body.transitions)
            try:
                texts = check_texts(body.texts, seconds)
                if body.captions:
                    lines = check_captions(body.captions.lines, body.captions.style, seconds)
                    # Captions are drawn like text items, in the chosen style.
                    texts += [
                        TextItem(text=c.text, style=body.captions.style, start=c.start, end=c.end)
                        for c in lines
                    ]
            except ValueError as error:
                raise HTTPException(400, str(error)) from None
            if not maker.start(clips, body.transitions, body.local_time, texts, music, body.quality):
                raise HTTPException(409, BUSY_MESSAGE)
        return maker.status()

    @app.get("/api/captions")
    def caption_status() -> CaptionJob:
        return finder.status()

    @app.post("/api/captions", status_code=202)
    def find_captions(body: ClipPlan) -> CaptionJob:
        with job_lock:  # so a file can't be deleted between checking and starting
            pieces, clips = load_clips(body)
            if not finder.start(pieces, clips, body.transitions):
                raise HTTPException(409, LISTENING_MESSAGE)
        return finder.status()

    @app.post("/api/chat")
    def chat(body: ChatRequest) -> ChatReply:
        """Ask Claude to turn the user's words into settings, and check them.
        This never starts a job: the page applies the settings, then uses
        Make video or Find the words as usual, with all their checks."""
        key = store.load()
        if key is None:
            raise HTTPException(400, "Please add your Claude API key first.")
        last = body.messages[-1] if body.messages else None
        if last is None or last.role != "user" or not last.content.strip():
            raise HTTPException(400, "Please type a message.")
        if len(body.messages[-1].content) > MAX_MESSAGE_CHARS:
            raise HTTPException(400, f"Please keep your message under {MAX_MESSAGE_CHARS} characters.")

        files = uploads.list()
        clip_ids = [f.id for f in files if f.kind != "music"]
        current = body.current
        if current.transition not in TRANSITIONS:
            current.transition = "fade"
        if current.quality not in QUALITIES:
            current.quality = DEFAULT_QUALITY

        def check_cut(pieces: list[Piece] | None, order: list[str], transition: str):
            """Check what the video would use: `pieces`, or (None) whole clips in
            `order`. Returns (checked pieces, video length), from the saved clip
            lengths (the files are not opened). Raises ValueError or HTTPException."""
            used = pieces or whole_clips(order)
            if not used:
                return [], 0.0
            transitions = [transition] * (len(used) - 1)
            checked, clips = pieces_to_clips(used, transitions, listen=False)
            return checked, total_seconds(clips, transitions)

        # The page's pieces, if they still fit (a clip may have been deleted since).
        try:
            current_seconds = check_cut(current.pieces, clip_ids, current.transition)[1]
        except (ValueError, HTTPException):
            current.pieces = None
            try:
                current_seconds = check_cut(None, clip_ids, current.transition)[1]
            except (ValueError, HTTPException):  # e.g. a clip's file vanished
                current_seconds = 0.0

        history = body.messages[-MAX_HISTORY:]
        while history[0].role != "user":  # Claude's conversation must start with the user
            history = history[1:]
        try:
            seen = {}  # what happens in each clip the app has looked at
            for f in files:
                summary = watcher.summary(f.id) if f.kind != "music" else None
                if summary and summary.state == "done":
                    seen[f.id] = describe(summary, f.kind)
            system = build_system_prompt(files, current, current_seconds, seen)
            answer = planner(key, system, history)
        except ChatError as error:
            raise HTTPException(error.status_code, str(error)) from None

        action = answer.action
        note = None
        if action != "none" and not clip_ids:
            action, note = "none", "First add a clip or picture on the right, then I can make your video."

        # While a video is being made or the words are being found, change
        # nothing: the screen must keep matching the work in progress.
        wants_change = action != "none" or answer != answer.model_copy(
            update=dict(clip_order=None, pieces=None, transition=None, texts=None, music=None,
                        remove_music=False, caption_style=None, quality=None)
        )
        if wants_change and (maker.is_running() or finder.is_running()):
            busy = BUSY_MESSAGE if maker.is_running() else LISTENING_MESSAGE
            return ChatReply(reply=answer.reply, edit=None, action="none", note=f"I haven't changed anything yet. {busy}")

        # Check the settings with the same rules as Make video.
        order = full_order(answer.clip_order, clip_ids)
        transition = answer.transition or current.transition
        cut = current.pieces  # None = whole clips
        if answer.pieces is not None:  # [] = whole clips again
            cut = [Piece(**p.model_dump()) for p in answer.pieces] or None
        try:
            edit = ChatEdit(
                clip_order=order,
                transition=answer.transition,
                remove_music=answer.remove_music,
                caption_style=answer.caption_style,
                quality=answer.quality,
            )
            # Every piece is checked, and the finished length too.
            checked, seconds = check_cut(cut, order or clip_ids, transition)
            if answer.pieces is not None:
                edit.pieces = checked if cut else []
            if answer.texts is not None:
                items = [TextItem(**t.model_dump()) for t in answer.texts]
                edit.texts = check_texts(items, seconds) if items else []
            elif current.texts and (order or transition != current.transition
                                    or answer.pieces is not None):
                # A new order, transition or cut can change the length: the texts kept must still fit.
                check_texts(current.texts, seconds)
            if answer.music is not None:
                edit.music = MusicPlan(id=answer.music.id, volume=answer.music.volume)
                load_music(edit.music)
        except (ValueError, HTTPException) as error:
            detail = error.detail if isinstance(error, HTTPException) else str(error)
            return ChatReply(
                reply=answer.reply, edit=None, action="none",
                note=f"Hmm, I couldn't do that one: {detail}",
            )

        changed = edit != ChatEdit()
        return ChatReply(reply=answer.reply, edit=edit if changed else None, action=action, note=note)

    @app.get("/api/videos/{name}")
    def get_video(name: str, download: bool = False) -> FileResponse:
        """The finished MP4: played in the page, or saved (?download=1, which
        tells the browser to save it under its own name)."""
        path = maker.video_path(name)
        if path is None:
            raise HTTPException(404, "That video was not found.")
        return FileResponse(path, media_type="video/mp4", filename=name if download else None)

    # The page itself. Mounted last so the /api routes above take priority.
    if frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    else:

        @app.get("/", response_class=PlainTextResponse)
        def frontend_missing() -> str:
            return "The page has not been built yet. Start the app with a script in scripts/."

    return app


app = create_app()
