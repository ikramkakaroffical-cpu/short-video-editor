# Short Video Editor Project

## Overview

This is a local app that edits short videos for the user. It is for people who make TikTok, Reels and YouTube Shorts and do not have time to edit them.
The user uploads clips and pictures, tells an AI chat what they want in normal words, and gets one finished video back.
The app does three things: joins clips into one video with transitions, adds text or captions, and adds background music.
Captions can be typed by the user, or made automatically from the voice in the video when the user asks for it.
It only edits what the user uploads. It does not create new video.

The user downloads the project from GitHub, runs it on their own PC, and adds their own Claude API key on the first screen.

## Current state

Done: NOED-2 (Step 1: the app opens), NOED-3 (Step 2: the screen), NOED-4 (Step 3: join clips), NOED-5 (Step 4: text) and NOED-11 (Step 5: captions from the voice). What exists now:

- First page: the user pastes their Claude API key. The backend checks it with Anthropic (`models.list`, free, no tokens) and saves it in `data/api_key.json`, so it is asked for only once. Keys with spaces or line breaks are refused. The full key is never logged or sent back to the page; the page only sees the last 4 characters.
- Main page: chat on the left half, "Your files" on the right half, and a "Change key" button to replace or remove the key.
- Chat half (`ChatPanel.tsx`): message list, typing box, Send (Enter sends, Shift+Enter is a new line). It is NOT connected to the AI yet: every message gets a fixed reply saying AI editing comes later. NOED-7 connects it.
- Uploads half (`UploadPanel.tsx`): drag and drop or "Choose files", several at once, uploaded one after another with a progress bar each. The list shows a preview picture (music shows ♪), name, length, size and a Delete button, plus the total "Clips: 0:47 of 1:30". Clips and pictures have ▲▼ arrows to change their order (music has none: it is not joined); the order is saved in `data/uploads/order.txt` and kept after a restart. Uploads stay after a restart.
- Make video bar (`MakeVideoBar.tsx`, bottom of the uploads half): one transition style for every join (menu, default Fade) and a "Make video" button. It joins clips and pictures in list order, shows "Making your video… 42%" with a progress bar (asks the backend once a second), then "Your video is ready" with an "Open video" link that opens the MP4 in a new tab. While a video is being made, Delete and the arrows are off. After a page refresh only a video still being made is shown. The proper player and save button are NOED-9.
- Text on video editor (`TextItemsEditor.tsx`, inside the Make video bar): "+ Add text" adds a row with the words (max 80 characters), a style menu (Bold / Clean / Highlight), "from" and "to" seconds (empty from = 0, empty to = until the end) and Remove. Up to 10 rows. Rows live in the page only (not saved after a refresh); NOED-7's chat will fill the same text items.
- Text (`backend/app/text.py`): drawn by FFmpeg `drawtext` in the same single run, after the joins. Decisions:
  - Font: Montserrat Bold, shipped in `backend/app/fonts/` with its licence (`OFL.txt`, SIL Open Font License). Same font with and without Docker.
  - Styles (`STYLES`): Bold = white, 6 px black outline, centre, 96 px; Clean = white text on ONE dark bar (black at 65%) across the safe area behind all lines, bottom, 60 px; Highlight = dark text (#111111) on a yellow box (#FFD400) per line, top, 60 px. Voice captions (NOED-11) are drawn with these same styles.
  - Safe area (keeps text clear of TikTok/Reels/Shorts buttons): 80 px from each side, top edge 260 px, bottom edge 380 px from the bottom.
  - Line breaks are measured with the real font (Pillow, `layout()`); at most 3 lines. If it doesn't fit, the size steps down 4 px at a time to a minimum (Bold 56, others 44), then the text is refused with "too long to fit".
  - Checks (`check_texts`, before the job starts): 1–80 characters after removing invisible/control characters and extra spaces; at most 10 items; style must exist; times must be numbers; start inside the video; end after start; end past the video is cut to the end.
  - The words go to FFmpeg in small files (`text_files()`, `textfile=` with `expansion=none`), never inside the command, so `% : ' \` show as typed. FFmpeg runs in a temporary folder holding these files and `font.ttf`, so filter paths have no Windows drive letters. Emojis are not in the font and show as empty boxes.
- Joining (`backend/app/render.py`): the input is an edit plan — clip ids in order, one transition per join, and text items `{text, style, start, end}` (`EditPlan` in `main.py`); NOED-7's chat must produce this same plan, and the backend checks it (`check_plan`) before running anything. One FFmpeg run: each clip is scaled to fit 1080x1920 and padded with black (never stretched), set to 30 fps, held on its last frame if short, and cut to its stored length; pictures are looped for 3 s; clips without sound get silence (`anullsrc`). Joins use `xfade` + `acrossfade` (0.5 s, never more than half the shorter clip) or `concat` for "none" (followed by `settb=1/30` so a later xfade accepts it). The whole output is also capped with `-t`, so a file that lies about its length can't make the video longer. Output: H.264 (`libx264 -preset veryfast -crf 20`), AAC 160k 48 kHz stereo, `+faststart`.
- Video jobs (`backend/app/video_job.py`, `VideoMaker`): one video at a time in a background thread. It is written to `data/outputs/<name>.part`, then renamed to `video-YYYYMMDD-HHMMSS.mp4` (time from the user's browser, because Docker's clock is UTC; a number is added if the name exists). Any error ends the job as "failed" with a plain message (details only in the log). FFmpeg's warnings go to a temporary file so a chatty FFmpeg can't freeze the app. Half-made `.part` videos are removed on start.
- Upload rules (checked in the backend; the page gets the limits from `GET /api/uploads` and checks early too):
  - Accepted: video MP4, MOV, WEBM, MKV; pictures JPG, JPEG, PNG, WEBP; music MP3, WAV, M4A (list in `backend/app/media.py`).
  - Up to 500 MB per file (`MAX_UPLOAD_BYTES` in `config.py`). Too-big uploads are refused from the announced size, before the body is received.
  - Clips plus pictures may total at most 90 s (`MAX_CLIP_SECONDS`). A picture counts as 3 s (`PICTURE_SECONDS`). Music does not count.
  - ffprobe checks the real contents: a file must really be what its extension says (a video renamed .png is refused). Length comes from the file header, then from each stream, then by reading the file through.
- Storage: each upload in `data/uploads/` is `<id>.<ext>` + `<id>.json` (original name, kind, seconds, size) + `<id>.thumb.jpg`. Ids are 12 random hex characters; the original name is only shown, never used as a path. A failed save removes all its pieces; cut-off `*.part` files are removed on start.
- Captions from the voice (`CaptionsEditor.tsx` in the Make video bar; backend `captions.py` + `caption_job.py`). Decisions:
  - Flow: pick a caption style (default Clean), click "Find the words"; the backend makes the joined sound of the current clips and transitions (`render_audio`: 16 kHz mono WAV, same timing as the finished video), turns speech into words, and groups them. The page shows each caption's time and words in an editable list ("Heard: English"); the user fixes words, removes lines (or empties them), then "Make video" sends `captions: {style, lines}` and they are drawn like text items. Captions don't count toward the 10-text limit (max 1000).
  - Model: faster-whisper "base", `device="cpu"`, `compute_type="int8"`, language detected automatically, `word_timestamps=True`, `vad_filter=True`. Downloaded once (about 145 MB, from Hugging Face — only the model is fetched, no audio is sent anywhere) into `data/models/` (`MODELS_DIR`), so Docker keeps it after a restart. While it downloads the page says so. The WAV is read with Python's `wave` + numpy and passed as samples, so faster-whisper's own audio decoder (`av`, whose versions clashed) is never used.
  - Grouping (`group_words`): up to 3 words per caption; a new caption after a 0.6 s pause or a sentence end (. ? !). A caption stays up until the next one while speech continues, lingers 0.3 s before a pause, is shown at least 0.3 s, and never overlaps the next.
  - Job (`CaptionFinder`): states idle / preparing / listening / done / no_speech / failed; one at a time; deleting files is blocked meanwhile. No speech -> "We couldn't hear any speech in your video, so no captions were added." and no captions. A failed first download says to check the internet. The job also returns the clip ids and transitions it was found for; the page compares them with the current ones and, if they differ, hides the captions with "Your clips changed — please find the words again" and doesn't send them. Caption rows live in the page only.
  - Both background jobs (`VideoMaker`, `CaptionFinder`) build on `JobRunner` in `jobs.py`; the page asks how they are going once a second with `usePolling` (`frontend/lib/usePolling.ts`).
- FFmpeg gets its filter graph from a file (`-filter_complex_script graph.txt` in the temporary folder), because many captions can make it longer than Windows allows for a command line. This option works on FFmpeg 5.1 (Docker) and newer; the newer `-/filter_complex` does not exist in 5.1.
- FFmpeg check on start: needs `ffmpeg`, `ffprobe`, and FFmpeg's `drawtext` filter (some very small FFmpeg builds lack it). If any is missing, the page shows a clear install message instead of the app.
- Backend API (`backend/app/main.py`): `GET /api/status`, `POST /api/key`, `DELETE /api/key`, `GET /api/uploads` (files, clip_seconds, max_clip_seconds, accepted_extensions, max_upload_bytes, transitions, text_styles, max_text_chars, max_text_items), `POST /api/uploads` (one file per request, field `file`), `PUT /api/uploads/order` (`{ids}`, must list every upload once), `DELETE /api/uploads/{id}` (409 while a video is being made), `GET /api/uploads/{id}/thumbnail`, `GET /api/video` (job: state idle/running/done/failed, progress, video, message), `GET /api/captions` (job: state, progress, message, language, captions, clips, transitions), `POST /api/captions` (`{clips, transitions}`; 202, or 409 if already listening), `POST /api/video` (`{clips, transitions, texts?, captions?: {style, lines}, local_time?}`; 202, or 409 if one is already being made), `GET /api/videos/{name}` (the MP4). The built frontend (`frontend/out/`) is served at `/`.
- Backend files: `config.py` (paths and limits), `key_store.py`, `key_check.py`, `ffmpeg_check.py`, `media.py` (kinds, ffprobe lengths, sound check, thumbnails), `uploads.py` (`UploadStore`, order), `render.py` (edit plan to FFmpeg command, and running it with progress), `text.py` (text styles, checks, line breaks, drawtext filters; uses Pillow), `fonts/` (Montserrat Bold + OFL licence), `jobs.py` (`JobRunner`, shared by the background jobs), `video_job.py` (`VideoMaker`), `captions.py` (speech model, listening, grouping, caption checks), `caption_job.py` (`CaptionFinder`), `main.py` (`create_app()` factory, used by tests).
- Frontend: one Next.js page (`frontend/app/page.tsx`) with components in `frontend/app/components/`; all backend calls go through `frontend/lib/api.ts` (uploads use XMLHttpRequest for progress); `frontend/lib/format.ts` formats lengths and sizes; `frontend/lib/usePolling.ts` asks the backend about a job once a second.
- Tests: backend `cd backend && uv run pytest` (tests marked `live` call the real Anthropic API using the `.env` key; tests make tiny real media with FFmpeg in `tests/conftest.py`; `test_render.py` makes real 1080x1920 videos for every transition and checks size, fps, codecs and length; `test_text.py` renders each text style on a black picture and checks pixel colours in the right place and time; `test_captions.py` and `test_caption_api.py` cover grouping, checks, the joined sound, 400 captions in one video, and the real speech model on `tests/fixtures/speech.wav` — a Windows text-to-speech voice saying "Hello everyone. Welcome to my channel. Today we are going to the beach." The real-model tests are marked `live` and download the model the first time); frontend `cd frontend && npm test` (Vitest + Testing Library; a fake XMLHttpRequest drives upload progress).
- Scripts: Mac and Linux Docker scripts share `scripts/docker-start.sh` and `scripts/docker-stop.sh`. The local scripts keep the backend's process id in `.run/` (git-ignored), check the id is really the app before acting, refuse to start if port 8000 is busy, and only report "running" once the app answers.

Not built yet: chat connected to AI (filling the edit plan, and starting captions when the user says "add captions"), music mixing, player and download.

## Development process

When instructed to build a feature:

1. Use your Atlassian tools to read the feature instructions from Jira
2. Develop the feature. Do not skip any step from the feature-dev 7 step process
3. Thoroughly test the feature with unit tests and integration tests, and fix any issues
4. Submit a PR using your GitHub tools

## AI design

When writing code to make calls to LLMs, use your llm-call skill to call the `claude-sonnet-5-5` model with the Anthropic Python SDK.
You should use Structured Outputs so that the chat reply can be turned into an edit plan: the order of clips, the transition between each pair, the text items with their style and timing, and the music track.
The AI never runs FFmpeg itself. It only returns the edit plan. The backend checks the plan and runs it.

The user enters their own Claude API key on the first screen. Save it in the data/ folder on their PC. Never commit it and never log it.
For development there is a CLAUDE_API_KEY in the .env file in the project root.

## Video design

- All video and audio work is done by FFmpeg, called from the backend.
- Every output is an MP4 in the Shorts shape: 1080x1920, 30 fps, H.264 video, AAC audio.
- Clips of other shapes are scaled and padded to fit. They are never stretched.
- A picture becomes a 3 second clip by default.
- Transitions use the FFmpeg xfade filter. Offer only these: none, fade, dissolve, slideleft, wipeleft.
- Text is drawn by FFmpeg. Offer exactly three ready styles: Bold (large white text with a black outline, centre), Clean (white text on a dark bar, bottom), Highlight (dark text on a yellow box, top).
- Captions from the voice: when the user asks for captions, the backend takes the audio of the finished cut and turns the speech into words with timings, using the faster-whisper Python package running on the user's PC. No audio is sent to any outside service and no second key is needed.
- Voice captions use the same three ready styles as typed text. They are shown a few words at a time, in time with the voice.
- The user can read and correct the caption words before the final video is made.
- If the video has no speech, tell the user clearly and add no captions.
- Music is mixed under the original sound at a lower volume and is cut to the length of the video.
- The total video is short, about one minute at most. Reject uploads that would make it much longer.
- Uploaded files go in data/uploads/ and finished videos go in data/outputs/.

## Technical design

- The app must run in two ways, and both must keep working after every feature: with Docker, and directly on the user's PC without Docker.
- With Docker: the entire project is packaged into a Docker container. FFmpeg is installed inside the container, so the user does not install it.
- Without Docker: the user installs Python with uv, Node.js and FFmpeg themselves. The same backend and frontend code is used, with no Docker-only paths or settings.
- faster-whisper is a normal backend dependency, so it is installed with the backend in both ways. Use a small speech model so it runs on an ordinary PC without a graphics card. The model is downloaded the first time captions are used, so tell the user to wait that one time.
- On start, the backend checks that FFmpeg can be found. If it is missing, the app shows a clear message telling the user to install it, instead of failing later.
- The README must explain both ways step by step: what to install, how to start, how to stop, and where to open the app.
- The backend should be in backend/ and be a uv project, using FastAPI.
- The frontend should be in frontend/ and use Next.js.
- There is no database and no sign in. This is a single user app on one PC.
- The data/ folder holds uploads, outputs and the saved key. With Docker it is mounted into the container so it stays after a restart. Without Docker the backend uses the same folder directly. It is in .gitignore.
- Consider statically building the frontend and serving it via FastAPI, if that will work.
- The main page is split in two: the chat on the left half, the upload area and file list on the right half.
- There should be scripts in scripts/ for the Docker way:

```bash
# Mac
scripts/start-mac.sh    # Start
scripts/stop-mac.sh     # Stop

# Linux
scripts/start-linux.sh
scripts/stop-linux.sh

# Windows
scripts/start-windows.ps1
scripts/stop-windows.ps1
```

- And scripts in scripts/ for the way without Docker:

```bash
# Mac and Linux
scripts/start-local.sh
scripts/stop-local.sh

# Windows
scripts/start-local.ps1
scripts/stop-local.ps1
```

Backend available at http://localhost:8000 in both ways

## Color Scheme

- Background: `#0f1115`
- Panel: `#181b22`
- Accent Blue: `#4f8cff` (buttons and links)
- Text: `#f2f4f8`
- Gray Text: `#8a91a0`
- Error Text: `#ff6b6b` (error messages only)
- Border: `#262a33` (faint lines around panels and inputs)
