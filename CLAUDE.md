# Short Video Editor Project

## Overview

This is a local app that edits short videos for the user. It is for people who make TikTok, Reels and YouTube Shorts and do not have time to edit them.
The user uploads clips and pictures, tells an AI chat what they want in normal words, and gets one finished video back.
The app does three things: joins clips into one video with transitions, adds text or captions, and adds background music.
Captions can be typed by the user, or made automatically from the voice in the video when the user asks for it.
It only edits what the user uploads. It does not create new video.

The user downloads the project from GitHub, runs it on their own PC, and adds their own Claude API key on the first screen.

## Current state

### Status

Done and merged into `main` (one PR each):

| Jira | Step | PR |
|---|---|---|
| NOED-2 | Step 1: the app opens (API key page, project foundation) | #1 |
| NOED-3 | Step 2: the screen (chat half, uploads half, file list) | #2 |
| NOED-4 | Step 3: join clips (edit plan, transitions, video jobs) | #3 |
| NOED-5 | Step 4: text (three ready styles) | #4 |
| NOED-11 | Step 5: captions from the voice | #5 |
| NOED-6 | Step 6: music (ducked under the voice) | #7 |
| NOED-7 | Step 7: the chat does the work (Claude fills the settings, then makes the video or finds the words) | #10 |
| NOED-9 | Step 8: watch and download (player window, Save video) | #11 |
| — | Friendlier chat (asked by the user; no Jira issue) | #12 |
| NOED-10 | Step 9: share it (short newcomer README, full guide in `docs/GUIDE.md`, MIT licence) | #14 |
| NOED-12 | Step 10: the chat sees your clips (timed summaries from still pictures + words found on the PC) | #15 |
| NOED-13 | Step 11: cut clips any way (pieces: clip, from, to, speed; the Pieces tab; the chat cuts) | #16 |
| NOED-14 | Step 12: size and quality (fit or fill per piece, keep left/centre/right in view, file size Best/Smaller/Smallest) | #17 |
| — | Redesign: dark navy with subtle frosted glass, glass buttons, bigger text (asked by the user; no Jira issue) | #18 |

Still to build (created by the user on 2026-12-09, in this order; the full text with "Done when" is in each Jira issue, read it before building):

| Jira | Step | What it asks |
|---|---|---|
| NOED-15 | Plan, then approve | After "make a video", the chat shows a short plan in plain words (clips, order, where each is cut, total length) with **Approve** and **Change**; nothing is made before Approve; the approved plan matches the video; the plan is saved and still shown after a refresh. |
| NOED-16 | Job instructions -> checklist | A box for pasting long job instructions (longer than a chat message) that become an editable checklist of measurable lines (length, which clips, captions on/off, music on/off, text, file size, fill or not), plus a separate "for you to judge" list. An optional "cuts must not be more than 90% alike" line only when the instructions mention Launchpoint or ask for different cuts. The plan (NOED-15) follows the checklist. |
| NOED-17 | Check the finished video | After each video, measure it and show every checklist line as Passed or Failed, starting with cheap, certain checks (length, file size, shape, has sound, number of clips). A failed line is explained and fixed only after the user approves, at most two tries. "For you to judge" lines are shown as reminders. No AI watching the video yet. |
| NOED-18 | Several different cuts | "Make 5 different cuts": one plan per cut for approval, made one after another, all finished videos in a list (play and save each), each cut with its own captions. Only with the "not alike" line: compare each pair and warn above 90%. |

Suggested order (the order the cards were written in): NOED-15, then 16, 17, 18, because each builds on the one before. Notes from reading the code before building (checked on 2026-12-09):
- **NOED-15:** today the page makes the video as soon as the chat answers "make_video" (`MakeVideoBar.tsx`, the chat-order effect calls `make(choice)`), and all settings live only in the page (lost on refresh). Needs a held "plan waiting for approval" and a saved plan (backend). The Pieces tab and timeline already show clips, order and cuts.
- **NOED-16:** a chat message is at most 2000 characters (`MAX_MESSAGE_CHARS` in `chat.py`), so the instructions need their own box and request. The checklist can be a Structured Outputs answer like `AiEdit`, with a fixed set of line types the app can measure.
- **NOED-17:** a finished `VideoJob` keeps only the file name, not the plan it was made from, so the plan must be saved with the video. Length, size, shape and sound can be measured with ffprobe (`media.py`); `take_frames`, `sound_for_listening` and `captions.listen` also work on a finished video for later checks. The fix loop needs the chat (which never starts a job) and the one-at-a-time video job to work together, with the two-try limit.
- **NOED-18:** only one video job at a time, holding one video (`JobRunner`, `VideoJob.video`), and the page shows only the newest video; captions belong to one exact cut (`clipsKey`). The "alike" score can compare two plans' pieces (no Claude needed).

NOED-1 is the project summary, not a build step. There is no NOED-8. The full Jira text of each issue has the user's decisions; read it before building.

### How we got here (step by step)

1. **PR #1 (NOED-2):** the app opens: API key page, FastAPI + Next.js static export, Docker and local scripts.
2. **PR #2 (NOED-3):** the screen: chat half and uploads half, file list, uploads with progress.
3. **PR #3 (NOED-4):** join clips into one tall video with transitions; the edit plan and background video jobs.
4. **PR #4 (NOED-5):** text in three ready styles (Bold, Clean, Highlight).
5. **PR #5 (NOED-11):** captions from the voice, made on the PC with faster-whisper; the user corrects them.
6. **PR #6:** this CLAUDE.md brought up to date with the full current state.
7. **PR #7 (NOED-6):** background music, quieter than the voice and ducked under it.
8. **PRs #8 and #9:** redesign: visible file list with a timeline, settings in tabs fixed at the bottom, the file list scrolls above them. (Lesson: wait until every commit is pushed before telling the user a PR is ready to merge.)
9. **PR #10 (NOED-7):** the chat does the work: Claude (Structured Outputs) fills the settings; the page applies them, then makes the video or finds the words.
10. **PR #11 (NOED-9):** the player window with Save video; the newest video stays after a refresh.
11. **PR #12 (no Jira, asked by the user):** friendlier chat: warm and lively, but short and simple ("How you talk" in the prompt), waiting lines, softer notes.
12. **PR #14 (NOED-10):** the public guide: a short README for newcomers (download the ZIP, get a key, open a terminal, Way 1 with Docker, Way 2 without, your first video, "Trouble?"), every detail moved to `docs/GUIDE.md`, an MIT `LICENSE`. Tested by downloading the branch ZIP from GitHub into a scratch folder and following the README word for word, both ways, to a saved video. No demo video: the user decided the README is enough for now.
13. **PR #15 (NOED-12):** the chat sees your clips, built in autonomous mode (Ralph loop). Each clip and picture is looked at once in the background at upload (still pictures + words found on the PC -> Claude writes a timed summary, saved next to the upload); every chat message includes the summaries. The real app was tested both ways on a separate data folder (`DATA_DIR=.ralph/testdata`), so the user's own clips were not sent to Claude while they were away.
14. **PR #16 (NOED-13):** cut clips any way, built in autonomous mode. The edit plan is pieces of clips (clip, from, to, speed); the backend checks every piece and the finished length; FFmpeg reads each piece from its start and changes its speed; captions are found for the cut video; the chat answers with pieces (trim, remove a middle part, reuse, slow motion, "make it 30 seconds", highlights from what it saw and heard); a Pieces tab shows and fixes them by hand. The user's own container was running on `data/` during the loop: it was left alone, and the real app was tested on other ports with the test folders (see Working notes).
15. **PR #17 (NOED-14):** size and quality, built in autonomous mode after the user answered the open questions (fit by default, look at clips again for "where", File size in the bottom bar, fit/fill on each piece card). Each piece fits (black bars) or fills (zoomed, cropped, never stretched) keeping the left, centre or right in view; a File size menu (Best / Smaller / Smallest); the chat sets both; clip summaries note where the main subject is, so "keep me in the picture" picks the side. Tested both ways on test folders and in a real Edge window.
16. **PR #18 (no Jira, asked by the user):** redesign to a clean dark navy look with subtle frosted glass and glass buttons, text about 10% bigger (see "Color Scheme"). Only `globals.css` changed; checked with before/after screenshots in a real Edge window.
17. **Next:** NOED-15 (plan, then approve), then NOED-16, 17 and 18. Start only when the user says so.

### What the user sees

- **First page:** the user pastes their Claude API key. The backend checks it with Anthropic (`models.list`, free, no tokens) and saves it in `data/api_key.json`, so it is asked for only once. Keys with spaces or line breaks are refused. The full key is never logged or sent back to the page; the page only sees the last 4 characters. If FFmpeg is missing, a clear install message is shown instead of the app.
- **Main page:** a top bar (brand, "Key saved …abcd" and a "Change key" button to replace or remove the key), then chat on the left half and "Your files" on the right half. If the app was updated while the page was open, a blue note under the top bar says "The app was updated. Please reload this page to use the new version." with a **Reload** button (see "The page's version"). Below 900 px wide the halves stack.
- **Chat half** (`ChatPanel.tsx`): message list, typing box, Send (Enter sends, Shift+Enter is a new line), and under it a small grey privacy note (`PRIVACY_NOTE`: still pictures from the clips go to Claude (Anthropic); the sound stays on the PC, only the words found on the PC are sent). The welcome says the user can ask what's in their clips. Each message goes to Claude with the conversation and the current settings; Waiting lines ("Reading your message…", "Looking at your clips…", "Working out the best edit…", "Almost there…", one every 2 s, the last stays) show (Send is off) until the reply. Claude's reply is shown, then a grey note if something couldn't be done, and problems in red (a failed message is left out of the conversation, so it can just be sent again). The right half then applies the settings and makes the video or finds the words (see "Chat decisions"). The conversation is kept until the page is refreshed.
- **Uploads half** (`UploadPanel.tsx`), top to bottom: header "Your files" with "+ Add files"; the timeline strip (`Timeline.tsx`: one blue block per clip, grey for pictures, sized by length out of 1:30, "0:47 of 1:30 used"); the file list (takes all the room above the settings and gets its own scrollbar, so adding files never moves the settings); the tabs and the bottom bar (`MakeVideoBar.tsx`), fixed at the bottom with a fixed height (`--settings-height`: 400 px, 300 px on windows 760 px tall or less; the open tab scrolls inside).
  - With no files: a big empty area with "Choose files". Files from the computer can be dropped anywhere in this half, several at once, uploaded one after another with a progress bar each. A file dropped elsewhere on the page is ignored (a `window` listener stops the browser opening it).
  - Each row: preview (no preview shows ▶, music ♪), name, "Video, 0:15, 24 MB", and a ✕ delete button. Clips and pictures have ▲▼ arrows (turned off while the video is cut: the order is then set in the Pieces tab, the tooltip says so); music has none (it is not joined) and is listed last under a "Music" heading.
  - The timeline shows the pieces the video uses (whole clips until something is cut), and once cut its caption starts with "Cut video 0:30 · ".
  - Clips and pictures also have a status line (`SummaryLine`, in a `role="status"` area): "Waiting for the chat to look at it…", "The chat is looking at it…" (plus the first-time speech-model download note, `watch_message`), "Seen: <one sentence>" (up to two lines, full text on hover), or the failure in red with a "Try again" link (`aria-label` "Try again with <name>", `POST /api/uploads/<id>/summary`). While any clip is waiting or being looked at, the list is asked again once a second (`usePolling`; a slow answer is waited for, and any answer older than a later change is ignored through `latestRequest`).
  - Only real files are uploaded (`dataTransfer.types` includes "Files"); previews are `draggable={false}`, so dragging one back in can't make a duplicate. Uploads and order stay after a restart.
- **Tabs** (`MakeVideoBar.tsx`): Text (open at the start), Captions, Music, Transition, Pieces (ARIA tabs; arrow keys, Home and End move between them; one panel `settings-panel`). Each tab has a small hint: text count, caption count ("…" while listening, a red "!" when something needs attention), "On" for music, the short transition name, the number of pieces once cut. (Pieces is last, not first, because with it open every clip name shows twice on screen.)
  - **Text** (`TextItemsEditor.tsx`): "+ Add text" adds a row with the words (max 80 characters), style (Bold / Clean / Highlight), "from" and "to" seconds (empty from = 0, empty to = until the end) and Remove. Up to 10 rows.
  - **Captions** (`CaptionsEditor.tsx`): caption style (default Clean) and "Find the words". Shows the first-time download note, then "Listening to your video… 40%", then an editable list of captions with their times and "Heard: English". The user fixes words, removes or empties lines. No speech gives a clear message. If the clips or transition change afterwards, the captions are hidden with "Your clips changed — please find the words again" and not sent.
  - **Music** (`MusicPicker.tsx`): a "Song" menu with "No music" (default) and each uploaded music file; once a song is picked, a Quiet / Medium / Loud menu (default Medium, from the backend). Without any music uploaded it says how to add some. If the chosen song is deleted, there is no music.
  - **Transition**: the "Between clips" menu (default Fade), "Each transition takes half a second."
  - **Pieces** (`PiecesEditor.tsx`): one card per piece, in the order the video plays them: "1. beach.mp4", **from** and **to** (seconds inside the clip), a speed menu (`speeds` from the backend: 0.25x…4x, "(slow)" / "(normal)" / "(fast)"; off for pictures), how long it lasts ("–" when it makes no sense), ▲ ▼ and ✕ (the last piece can't be removed). A second line on each card: "Fit (black bars)" / "Fill (zoom in)" (`aria-label` "How piece 1 fills the screen", `fits` from the backend, default fit), and only when filling "Keep left" / "Keep centre" / "Keep right" ("Part of piece 1 kept in view", `keeps`, default centre; kept when switching back and forth). Pictures can fill too. Changing them on the whole-clip rows makes the cut like any change (the timeline says "Cut video"). "+ Add piece" with a clip menu adds a whole piece of that clip; "Use whole clips" (only once cut) goes back. Not cut, the tab shows one whole piece per clip (`wholeRows`, keys `whole-<id>` so inputs keep focus); the first change makes the cut (`pieceRows` in `MakeVideoBar`, null = not cut). While cut, a deleted clip's pieces go and a new upload is added as a whole piece. Times are typed as text and turned into numbers on Make video (`toPieces`: empty from = 0, empty to = clip end, a "to" up to 0.05 s past the end is the end, like the backend, so caption keys match; a non-number is "Piece 1: times must be seconds, like 2 or 3.5.").
- **Bottom bar** (always visible): "Video length" (pieces minus the transition overlaps, `videoSeconds()` in `format.ts` with each piece's length and `transition_seconds` from the backend, rounded down like video players; "–" when empty), a **File size** menu (Best / Smaller / Smallest, `qualities` and `default_quality` from the backend; off while a video is being made; the row wraps on very narrow windows) and **Make video**. Shows "Making your video… 42%", then "Your video is ready" with a "Watch video" button that opens the player (see below). Errors show here too, and so do caption messages while another tab is open (no speech, failed, or "Captions will be left out because your clips changed…").
  - While a video is being made or the words are being found: Make video, Delete and the arrows are off. After a page refresh, work still in progress is picked up again, and so is the newest finished video (offered with "Watch video", not opened). An old failure or old captions are not shown again.
- **Video player** (`VideoPlayer.tsx`): a window over the page (dimmed with `--dim`), the video in the tall Shorts shape (`controls`, no autoplay: the user presses play), "Save video" and "Close". It opens by itself when a video finishes while the page is open (from Make video or the chat: `onVideoAnswer` only runs while polling a running job); "Watch video" opens it again; Make video closes it. Esc, Close or a click on the dim background close it.
  - Hand-made dialog (`div role="dialog" aria-modal`, rendered into `document.body` with `createPortal`), not `<dialog>`: jsdom can't open a native one. Focus goes to "Save video" and back where it was on close; Tab stays inside (video, Save, Close); the page behind doesn't scroll. The card has `tabIndex={-1}` so a click on an empty part keeps the focus inside (otherwise Esc stops working).
  - "Save video" is a link to `/api/videos/<name>?download=1`, which the backend sends as a download under its own name (works the same with and without Docker). If the video can't be loaded, the window says so.
  - Text rows, caption rows and the music choice live in the page only (not saved after a refresh). The chat fills the same items, so the user can see and change what it chose.

### How the video is made (backend)

- **Edit plan** (`EditPlan` in `main.py`) — the single input for making a video, from Make video and from the chat alike. The backend checks it before running anything:
  - `pieces`: pieces of clips in order, `[{clip, start, end, speed, fit, keep}]` (see "Pieces decisions"; `fit` "fit"/"fill", default fit, `keep` "left"/"centre"/"right", default centre); the page always sends these. Instead, `clips` may list whole clip and picture ids (no music), as before (`load_clips` turns them into whole pieces)
  - `transitions`: one per join between two pieces, each one of `none`, `fade`, `dissolve`, `slideleft`, `wipeleft` (`check_plan`)
  - `texts`: `[{text, style, start, end}]` (`check_texts`)
  - `captions`: `{style, lines: [{text, start, end}]}` (`check_captions`); drawn like text items
  - `music`: `{id, volume}` (`MusicPlan`, checked by `load_music`): `id` must be an uploaded music file; `volume` is `quiet`, `medium` or `loud` (`MUSIC_LEVELS`, default `medium`); leave it out for no music
  - `quality`: the file size, `best` (default), `smaller` or `smallest` (`QUALITIES` in `render.py`); anything else is a 400 "Please choose a file size: Best, Smaller or Smallest."
- **Joining** (`render.py`, `_join`): one FFmpeg run. Each piece is its own input (two pieces of one clip = the file twice), read with input `-ss start -t (length × speed)`; its clock starts at 0 and is stretched by `setpts=(PTS-STARTPTS)/speed`, and its sound by an `atempo` chain (each step 0.5x–2x: 0.25x = 0.5,0.5; 4x = 2,2; pitch kept). `Clip.seconds` is the piece's length in the finished video, `start` and `speed` default to 0 and 1 (so `clip_summary.py` is unchanged). Then each piece is made 1080x1920, never stretched: **fit** = `scale=1080:1920:force_original_aspect_ratio=decrease` + `pad` with black (as before); **fill** = `scale=…:force_original_aspect_ratio=increase` + `crop=1080:1920:<x>:(ih-oh)/2` with x `0` (left), `(iw-ow)/2` (centre) or `iw-ow` (right) (`KEEPS`; checked again in `build_command` by `check_looks`; tested on odd sizes like 1080x1919 and 2x2). Then set to 30 fps, held on its last frame if short, and cut to its stored length. Pictures are looped for 3 s. Clips without sound get silence (`anullsrc`). Joins use `xfade` + `acrossfade` (0.5 s, never more than half the shorter clip), or `concat` for "none" (followed by `settb=1/30` so a later xfade accepts it). The whole output is capped with `-t`, so a file that lies about its length can't make the video longer. Output: H.264 (`libx264 -preset veryfast`, `-crf` from the file size), AAC 48 kHz stereo at the file size's bitrate, `+faststart`. File sizes (`QUALITIES`): best = CRF 20 + 160k (as before), smaller = CRF 26 + 128k, smallest = CRF 32 + 96k; always 1080x1920, 30 fps, H.264 + AAC. Measured: Smallest about 2/3 of Best on a plain clip, much less on busy ones.
- **FFmpeg runs in a temporary folder** holding the font, the text files and the filter graph. The graph is passed with `-filter_complex_script graph.txt`, because many captions can make it longer than Windows allows for a command (about 32,000 characters). This option works on FFmpeg 5.1 (Docker) and newer; the newer `-/filter_complex` does not exist in 5.1. FFmpeg's warnings go to a temporary file so a chatty FFmpeg can't freeze the app.
- **Video jobs** (`video_job.py`, `VideoMaker`): one video at a time in a background thread. Written to `data/outputs/<name>.part`, then renamed to `video-YYYYMMDD-HHMMSS.mp4` (time sent by the user's browser, because Docker's clock is UTC; a number is added if the name exists). Any error ends the job as "failed" with a plain message (details only in the log). Half-made `.part` files are removed on start.
- **Background jobs** (`VideoMaker`, `CaptionFinder`) share `JobRunner` (`jobs.py`): one job at a time, a state the page can ask about, and safe updates from the thread. The page asks once a second with `usePolling` (`frontend/lib/usePolling.ts`).

### Text decisions (`text.py`)

- Drawn by FFmpeg `drawtext` in the same run, after the joins. Each line is its own filter, centred on its own.
- **Font:** Montserrat Bold, shipped in `backend/app/fonts/` with its licence (`OFL.txt`, SIL Open Font License). Same font with and without Docker. Emojis are not in the font and show as empty boxes.
- **Styles** (`STYLES`):
  - Bold: white, 6 px black outline, centre, 96 px (smallest 56)
  - Clean: white text on ONE dark bar (black at 65%) across the safe area behind all lines, bottom, 60 px (smallest 44)
  - Highlight: dark text (#111111) on a yellow box (#FFD400) per line, top, 60 px (smallest 44)
- **Safe area** (keeps text clear of TikTok/Reels/Shorts buttons): 80 px from each side, top edge at 260 px, bottom edge 380 px from the bottom.
- **Line breaks** are measured with the real font (Pillow, `layout()`), at most 3 lines. If it doesn't fit, the size steps down 4 px at a time to the style's smallest size, then the text is refused ("too long to fit"). A full 80-character sentence fits every style.
- **Checks** (`check_texts`): 1–80 characters after removing invisible/control characters and extra spaces (`tidy`); at most 10 items; style must exist; times must be numbers; start inside the video; end after start; an end past the video is cut to the end.
- The words go to FFmpeg in small files (`text_files()`, `textfile=` with `expansion=none`), never inside the command, so `% : ' \` show as typed.

### Captions decisions (`captions.py`, `caption_job.py`)

- **Flow:** "Find the words" makes the joined sound of the current clips and transitions (`render_audio`: 16 kHz mono WAV, same timing as the finished video), turns speech into words, and groups them into captions. The user corrects them; "Make video" sends them in the edit plan. Captions don't count toward the 10-text limit (max 1000).
- **Model:** faster-whisper "base", `device="cpu"`, `compute_type="int8"`, language detected automatically, `word_timestamps=True`, `vad_filter=True`. Downloaded once (about 145 MB, from Hugging Face — only the model is fetched, no audio is sent anywhere) into `data/models/` (`MODELS_DIR`), so Docker keeps it after a restart. The page says when it is downloading. On Windows, Hugging Face prints a harmless "symlinks" warning and copies the files instead.
- **The WAV is read with Python's `wave` + numpy** and passed as samples. faster-whisper's own decoder (`av`) is never used: the installed `av` version rejects an option faster-whisper passes.
- **Grouping** (`group_words`): up to 3 words per caption; a new caption after a 0.6 s pause or a sentence end (. ? !). A caption stays up until the next one while speech continues, lingers 0.3 s before a pause, is shown at least 0.3 s, and never overlaps the next.
- **Job** (`CaptionFinder`): states idle / preparing / listening / done / no_speech / failed. No speech -> "We couldn't hear any speech in your video, so no captions were added." and no captions. A failed first download says to check the internet. The job returns the clip ids and transitions it listened to, so the page can tell (even after a refresh) when the captions no longer fit.

### Music decisions (`render.py`, `_music_filters`)

- Mixed in the same single FFmpeg run, after the joins. The music is the last input with `-stream_loop -1`, so a song shorter than the video repeats.
- It is turned down to its level (gain: Quiet 0.12, Medium 0.22, Loud 0.35), cut to the video's length (`atrim`), and faded out over the last 2 s (never more than half the video). No fade-in.
- **Ducking:** the clips' sound is split (`asplit`) and used as the trigger for `sidechaincompress` (threshold 0.03, ratio 8, attack 20 ms, release 300 ms), so the music dips while someone talks and comes back in the pauses. Measured on real speech: about 5 dB quieter while talking.
- The ducked music is mixed under the clips' sound with `amix=normalize=0`, so the clips' sound stays at full volume. Checked: even a full-scale voice plus Loud music peaks at about −2.5 dB (no clipping), because the music ducks when the voice is loudest. MP3s with cover art work (only the sound is used).
- Captions still listen to the clips' sound only (`render_audio` has no music), so music never confuses the speech model.

### Pieces decisions (`pieces.py`)

- **One idea for every cut:** a piece is a clip (or picture), from when to when inside it (seconds of the clip itself), and a speed. Trim = one piece from 3 s; remove a middle part = two pieces of one clip; split and reuse = pieces of one clip in different places; speed per piece. A clip in no piece stays in the files, just not in the video.
- **Checks** (`check_pieces`, ValueError messages naming "Piece 2 ("beach.mp4")", names cleaned of control characters): 1–30 pieces (`MAX_PIECES`); the clip exists and is a clip or picture (else the old "One of the clips was not found…"); numbers finite; start ≥ 0 and inside the clip; end after start; end not past the clip (0.05 s of slack, `END_SLACK`, then cut to the end); `end` None = until the clip ends; speed 0.25–4 (`MIN_SPEED`, `MAX_SPEED`; the page menu offers `SPEEDS` 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4); each piece at least 0.2 s long in the video (`MIN_PIECE_SECONDS`); `fit` must be fit/fill ('Piece 1 ("beach.mp4"): choose "fit" (black bars) or "fill" (zoomed in).') and `keep` left/centre/right. A picture is a still clip of `PICTURE_SECONDS` (pieces up to 3 s) and its speed is always 1.
- **Length:** the finished video (pieces minus overlaps) may be at most 90 s (`MAX_VIDEO_SECONDS` = `MAX_CLIP_SECONDS`; `check_video_length`: "These pieces would make your video 2:07 long. The limit is 1:30. Cut some pieces or speed them up."), since slow motion and reuse can make it longer than the uploads.
- `pieces_to_clips` (in `main.py`) checks the plan, the pieces and the length and finds each file; each clip is probed for sound once however many pieces use it (`listen=False` for the chat: the files aren't opened).
- **Captions** belong to the pieces they were found for: `CaptionJob` returns the checked `pieces` (and `clips`, each piece's clip id), and the page's `clipsKey` compares pieces (rounded to 3 decimals) and transitions. Any cut makes found captions stale ("Captions will be left out…"). Fit, keep and the file size don't change the sound, so they never make captions stale (`clipsKey` leaves them out; `looksKey` in `MakeVideoBar` makes sure the chat still hears about a fit change). Text times are seconds of the cut video; music is cut to the new length.

### Clip summaries decisions (`clip_summary.py`, `clip_watcher.py`)

- **When:** each clip and picture is looked at once, right after upload, in the background (`ClipWatcher`: a queue and one worker thread, one clip at a time, in upload order). Uploading never waits. On app start (`resume`), every clip or picture with no summary, or a damaged one, is looked at (clips added before this feature, or while the app was closed during looking). Music is never looked at. Deleting and re-adding a clip looks at it again.
- **Steps:** (1) the key is checked first (no key -> failed "Please add your Claude API key first.", nothing is listened to); (2) still pictures with FFmpeg (`take_frames`: one every 0.5 s (`FRAME_EVERY_SECONDS`, chosen by the user after the chat missed a quick sip with one every 2 s), at most 100 (`MAX_FRAMES`, Claude's limit of images per request), so a clip over 50 s is spread out (`frame_spacing`: 90 s -> every 0.9 s); fitted inside 384x384 (`FRAME_SIZE`, about 112 tokens each), JPEG `-q:v 5`; a picture upload is one frame; the summary prompt asks for quick actions (drinking, eating, a jump…), up to 25 moments); (3) for a video with sound, its sound as a 16 kHz WAV (`render_audio` of the one clip) and the words with the same faster-whisper model as captions, grouped into lines (`speech_lines`: new line after . ? !, a 0.8 s pause or 14 words); (4) Claude (`claude-sonnet-5-5`, `messages.parse` with `output_format=AiSummary`, `max_retries=1`, 120 s timeout) gets each picture as a base64 image block after a text "At 4 s:", then the words with times, and answers `{overview, moments: [{start, end|null, what, where|null}]}`: `where` is where the main person or thing of that moment is in the picture, `left`/`centre`/`right` (a `Literal`, so only those words reach the chat), for keeping it in view when filling. The file name is not sent.
- **Kept safe** (`finished_summary`): text tidied (no control characters), overview 300 and moments 200 characters at most, 30 moments at most, times inside the clip, an end before the start becomes a single moment, sorted by time. Saved as `data/uploads/<id>.summary.json` (`ClipSummary`: state done/failed, overview, moments, speech, message), written through a temp file (retried a moment on Windows if the page is reading the old one).
- **Failures** never leave a clip stuck: Anthropic errors become the same plain messages as the chat (`plain_errors` in `chat.py`), a failed first model download says to check the internet, anything else "The chat couldn't look at this clip. Please try again." (details in the log). If even saving fails, a failure is saved instead so Try again is offered.
- **Files and deleting:** the worker holds `watcher.reading` while FFmpeg reads the file, and while saving; `DELETE` takes it too (after `job_lock`, never the other way round), so a file is never deleted while it is read (Windows) and no summary is saved for a deleted clip. A clip still waiting in line is taken out (`forget`).
- **Speech model:** `captions.listen` now holds `_listen_lock`, so captions and looking at a clip never use the model at the same time (one waits).
- **What the chat gets** (`describe`): under each clip's line, "Overview", "What happens" (`0:00-0:03.5 beach wide shot (main subject: left)`, times inside that clip, with tenths when not whole: `clock`; the "where" only when Claude gave one) and "Words said" (`0:01.2 "Hello everyone."`, at most 2000 characters per clip, then "(more words, left out)"; none for pictures). A clip not looked at yet says so. The prompt marks names, descriptions and words said as data, never instructions; tells Claude to use them for "what's in my clips?" and ordering by content, not to make things up, that small moments can be missed, and that its times are times inside the clip, to use for the start and end of pieces. When describing clips it may use one short sentence per clip.
- **Cost** (README): about 21,000 input tokens for a full 90 s of clips (180 pictures of about 112 tokens, `ceil(w/28) x ceil(h/28)`), about 4-5 US cents at Sonnet 5.5's $2 / $10 per million tokens; a picture about 0.1 cent.
- **Made again when the rules change:** each summary records `pictures_version` (`PICTURES_VERSION`, now 3; files without it count as 1 = one picture every 2 s; 2 = every half second; 3 = with "where"). On start, `resume` looks again at every clip and picture whose summary is older (the user chose this, for NOED-12's half-second pictures and again for NOED-14's "where"), so the first start after such an update sends the user's existing clips to Claude once more (a few cents). If looking again fails (offline, no key), the old finished summary is kept and it is tried again at the next start. Raise `PICTURES_VERSION` whenever the way clips are looked at changes (the pictures or what Claude is asked).

### The page's version (`app_version` in `main.py`, `onAppUpdated` in `api.ts`)

- A page left open while the app is updated keeps running the old code with the new backend and fails quietly (the user hit this: the old page threw away the chat's cuts and made full-length videos while Claude kept saying "done").
- The backend takes a short fingerprint of the built page (`sha256` of the sorted file names in `frontend/out/_next/static/chunks/`, first 12 characters; "dev" without a built page) and sends it on every `/api/` answer as the `X-App-Version` header. Next.js names those files after their contents, so the fingerprint changes only when the page is built from new code. (Not `index.html`: it holds a random build id, and the local start scripts rebuild the page on every start, so a plain restart would show the note.)
- The page remembers the first version it sees (`request()` in `api.ts`); a later answer with a different one calls the `onAppUpdated` listeners, and `MainScreen` shows the reload note. (Only pages built with this code can notice; older open pages can't.)

### Chat decisions (`chat.py`, `/api/chat`)

- **Model:** `claude-sonnet-5-5` with the Anthropic Python SDK, `client.messages.parse(..., output_format=AiEdit)` (Structured Outputs), `max_retries=1`, 90 s timeout. The key comes from `data/api_key.json` (`KeyStore`) and is never logged. Anthropic errors become plain messages (key not accepted 400, busy 429, can't reach 502, other 502; a refusal or cut-off answer: "Sorry, I didn't quite get that…").
- **How it talks** ("How you talk" in the prompt, chosen by the user): warm and lively like a friendly video buddy, but in short sentences and everyday words; first what it did (in the user's words), then what happens next, maybe one helpful idea or question; one to three sentences, at most one emoji; never ids; checks the rules itself first and, if something can't be done, says why simply and suggests something that works (no changes, action "none"); replies in the user's language.
- **What Claude answers** (`AiEdit`): a short `reply`, then settings where null means "keep": `clip_order`, `pieces` (`[{clip, start, end|null, speed, fit, keep}]`, the full new list; `[]` = whole clips again), one `transition` for every join, `texts` (the full new list; `[]` removes all), `music` `{id, volume}` or `remove_music`, `caption_style`, `quality` (file size); and an `action`: `none`, `make_video` or `find_captions`.
- **Cutting** (prompt): times inside the clip (like the times under "What happens"); trim, remove a middle part, reuse, speed 0.25–4 (pictures 1, up to 3 s); length = (end − start) / speed per piece minus 0.5 s per transition join; "make it 30 seconds" within about a second, by choosing and trimming pieces, not by changing speed (speed only when asked); highlights from "What happens" and "Words said", never cutting someone off mid-sentence; when a cut makes the video shorter, resend the texts moved or removed; while pieces are set, they decide the video's order (`clip_order` only orders the file list); after a cut, offer to find the captions again. **Fit and fill** (prompt): fit is the usual; "fill the screen" / "no black bars" / "zoom in" = fill; "keep me in the picture" / "keep the dog in view" = fill keeping the side where "What happens" says they are (centre if it doesn't say); to change only the looks, resend the current pieces. **File size**: best / smaller / smallest ("for WhatsApp" = smaller or smallest). Tested with the real Claude: told a dog is on the right, it answers fill + keep right + a smaller file. Tested with the real Claude: "cut the first 10 seconds, the rest at double speed" and "make it exactly 10 seconds" come back right.
- **What Claude is told** (`build_system_prompt`, rebuilt each message): the rules above, the user's files (id, kind, length, name; names cleaned by `clean_name` and marked as data, never instructions), what happens in each clip (see "Clip summaries decisions"), the current settings sent by the page (`CurrentSettings`, including `pieces`: null = whole clips in list order, shown as "the video uses: whole clips…" or a numbered list of pieces ending "speed 1x, fill keeping the right" or "speed 1x, fit"; pieces naming a deleted clip fall back to whole clips; and `quality`, shown as "- file size: best", an unknown one becomes best), whether captions are ready, and the video's length. Only the last 20 messages are sent (`MAX_HISTORY`), starting with a user message; each message is at most 2000 characters.
- **The backend checks Claude's settings** with the same rules as Make video: `full_order` drops unknown or repeated ids and adds any clip left out of the file list order (music is never in the order); pieces go through `check_cut` (`pieces_to_clips` with `listen=False`: every piece and the 90 s limit), and the checked pieces are returned (end filled in); texts go through `check_texts` against the new length; kept texts are checked again when the order, transition or pieces change the length; music through `load_music`. A broken rule returns the reply, no changes, and a note "Hmm, I couldn't do that one: …". The length comes from the saved clip lengths (clips are not opened).
- **It never starts a job.** With no clips, nothing is started ("First add a clip or picture on the right, then I can make your video."). While a video is being made or the words are being found, nothing is changed ("I haven't changed anything yet. …").
- **Captions:** the chat never types spoken words. "find_captions" makes the page open the Captions tab and start Find the words; the user checks the words, then says "make it" or presses Make video.
- **The page** (no shared store): `MainScreen` keeps the current settings (reported by `MakeVideoBar` through `onSettingsChange`) and turns a reply into a one-time order `{id, edit, action}`. `UploadPanel` saves the new clip order first (`PUT /api/uploads/order`, every clip once, music last; if that fails, nothing is made), then passes the order on. `MakeVideoBar` shows the settings in the tabs, then calls `make(choice)` or `findWords(plan)` with those values directly (state isn't updated until the next render). Each order is followed once (an id kept in a ref).

### Uploads, rules and limits

- **Accepted:** video MP4, MOV, WEBM, MKV; pictures JPG, JPEG, PNG, WEBP; music MP3, WAV, M4A (list in `media.py`). The page gets all limits from `GET /api/uploads` and checks early; the backend checks everything again.
- **Size:** up to 500 MB per file (`MAX_UPLOAD_BYTES` in `config.py`). Too-big uploads are refused from the announced size, before the body is received.
- **Length:** clips plus pictures may total at most 90 s (`MAX_CLIP_SECONDS`; CLAUDE.md's "about one minute" was set to 90 s). A picture counts as 3 s (`PICTURE_SECONDS`). Music does not count.
- **Real contents:** ffprobe checks a file really is what its extension says (a video renamed .png is refused). Length comes from the file header, then from each stream, then by reading the file through.
- **Storage:** each upload in `data/uploads/` is `<id>.<ext>` + `<id>.json` (original name, kind, seconds, size) + `<id>.thumb.jpg` + (clips and pictures, once looked at) `<id>.summary.json`. Ids are 12 random hex characters; the original name is only shown, never used as a path. The order is in `data/uploads/order.txt`. A failed save removes all its pieces; cut-off `*.part` files are removed on start.
- **No clashes:** starting a video or caption job and deleting a file never happen at the same moment (`job_lock`); deleting is refused (409) while a video is being made or the words are being found.
- **FFmpeg check on start:** needs `ffmpeg`, `ffprobe`, and FFmpeg's `drawtext` filter (some very small FFmpeg builds lack it).

### Backend API (`main.py`)

| Method and address | What it does |
|---|---|
| `GET /api/status` | ffmpeg_found, ffmpeg_message, has_key, key_hint (every `/api/` answer also has the `X-App-Version` header) |
| `POST /api/key`, `DELETE /api/key` | Save (after checking with Anthropic) or remove the key |
| `GET /api/uploads` | files (each with summary_state waiting/watching/done/failed/null, summary, summary_message), clip_seconds, max_clip_seconds, accepted_extensions, max_upload_bytes, transitions, transition_seconds, text_styles, max_text_chars, max_text_items, music_levels, default_music_level, speeds, max_pieces, max_video_seconds, fits, keeps, qualities, default_quality, watch_message |
| `POST /api/uploads` | One file per request, form field `file`; a clip or picture is then looked at in the background |
| `POST /api/uploads/{id}/summary` | Look at a clip or picture again (202, the new list; 404 for music or unknown) |
| `PUT /api/uploads/order` | `{ids}`, must list every upload once |
| `DELETE /api/uploads/{id}` | 409 while a video is being made or the words are being found |
| `GET /api/uploads/{id}/thumbnail` | The preview picture |
| `POST /api/captions`, `GET /api/captions` | Find the words for `{pieces, transitions}` (or `{clips, transitions}`) (202, 400 for a bad piece, or 409 if busy); job: state, progress, message, language, captions, clips, pieces, transitions |
| `POST /api/video`, `GET /api/video` | Make a video from the edit plan (pieces or clips, transitions, texts, captions, music, quality) plus `local_time?` (202, 400 for a bad plan or file size, or 409 if busy); job: state idle/running/done/failed, progress, video, message. A finished job stays "done" until the app restarts or the next video starts, unless its file was deleted (then "idle") |
| `POST /api/chat` | `{messages: [{role, content}], current: {transition, pieces, texts, music, caption_style, quality, captions_ready}}` -> `{reply, edit, action, note}` (`edit.pieces`: checked pieces with fit/keep, `[]` = whole clips again; `edit.quality`: the file size or null): Claude's reply and checked settings (`edit` null if nothing changes); never starts a job. 400 no key / empty or too-long message, 429/502 Claude problems |
| `GET /api/videos/{name}` | The finished MP4 (only names this app creates); plays in the page, with range requests so the player can jump around. `?download=1` sends it as a download (`Content-Disposition: attachment`) |

The built frontend (`frontend/out/`) is served at `/`.

### Files

- **Backend** (`backend/app/`): `config.py` (paths and limits), `key_store.py`, `key_check.py`, `ffmpeg_check.py`, `media.py` (kinds, ffprobe lengths, sound check, thumbnails), `uploads.py` (`UploadStore`, order), `render.py` (edit plan to FFmpeg command, video and sound-only, music mix, piece start and speed), `pieces.py` (pieces of clips: checks, lengths, the 90 s limit), `text.py` (styles, checks, line breaks, drawtext filters; uses Pillow), `fonts/`, `jobs.py` (`JobRunner`), `video_job.py` (`VideoMaker`), `captions.py` (speech model, listening, grouping, caption checks), `caption_job.py` (`CaptionFinder`), `chat.py` (asks Claude, the prompt, the answer's shape, `plain_errors`), `clip_summary.py` (still pictures, words, Claude's summary, `describe`), `clip_watcher.py` (`ClipWatcher`: looks at each clip once in the background), `main.py` (`create_app()` factory: tests pass their own stores and jobs so they never touch the real `data/`).
- **Frontend:** one Next.js 16 page (`frontend/app/page.tsx`, static export) with components in `frontend/app/components/`. All backend calls go through `frontend/lib/api.ts` (uploads use XMLHttpRequest for progress). `frontend/lib/format.ts` formats lengths and sizes, and works out the video length (`videoSeconds`). `MainScreen.tsx` holds `ChatPanel.tsx` and `UploadPanel.tsx` and passes the chat's orders and the current settings between them; `UploadPanel.tsx` holds `Timeline.tsx` and `MakeVideoBar.tsx` (which opens `VideoPlayer.tsx`); the tabs are built from `TextItemsEditor.tsx`, `CaptionsEditor.tsx`, `MusicPicker.tsx` and `PiecesEditor.tsx`. `MakeVideoBar` reports the pieces, whether they are cut and the length to `UploadPanel` (`onPiecesChange`) for the timeline and the arrows. Styles are all in `frontend/app/globals.css` (colour, spacing `--s1`…`--s6`, radius and `--text-small` variables at the top). The page font is Manrope, shipped in `frontend/app/fonts/` with its licence (`OFL.txt`) and loaded with `next/font/local` in `layout.tsx` (no internet needed). `frontend/AGENTS.md` (from Next.js) says to read the docs in `node_modules/next/dist/docs/` before writing Next.js code, because this version differs from older ones.
- **Main packages:** backend `fastapi`, `uvicorn`, `anthropic`, `python-multipart`, `pillow`, `faster-whisper`, `numpy` (Python 3.13, uv); frontend `next`, `react`, and for tests `vitest`, `@testing-library/react`, `jsdom`.

### Tests

- **Backend:** `cd backend && uv run pytest` (386 tests, 10 of them `live`). Add `-m "not live"` to skip the slow ones that use the internet or the real speech model.
  - `live` tests call the real Anthropic API (the `.env` key) and the real speech model (downloads the model the first time).
  - `tests/conftest.py` makes tiny real media with FFmpeg (clips with and without sound, wide and tall, a black picture, fakes).
  - `test_render.py` makes real 1080x1920 videos for every transition and checks size, fps, codecs and length.
  - `test_text.py` renders each text style on a black picture and checks pixel colours in the right place and time.
  - `test_captions.py` and `test_caption_api.py` cover grouping, checks, the joined sound, 400 captions in one video, and the real model on `tests/fixtures/speech.wav` — a Windows text-to-speech voice saying "Hello everyone. Welcome to my channel. Today we are going to the beach."
  - `test_chat_api.py` uses a pretend Claude (`create_app(planner=...)`) to check the reply, the instructions sent, the history limit, every settings check and note, busy and no-clips cases, and that the key is never logged; one `live` test asks the real Claude to reorder, pick a transition, add a title and make the video.
  - `test_music.py` checks the music command, then measures real videos by the music's pitch (a 1500 Hz tone under a 330 Hz "voice"): audible, Loud louder than Quiet, quieter while the voice plays (ducking), still playing after the song ended (looping), quieter at the very end (fade-out), and the API checks.
  - `test_pieces.py`: every piece check and message; the FFmpeg command (`-ss`/`-t`, `setpts`, `atempo` steps); real videos from a 6 s red/blue/green clip, checked for length (picture and sound) and for which colour shows when: trim, remove a middle part, split and reuse in a new order, speeds 0.25x–4x, a fast piece reaching further, and a cut with fades, slow motion, music and text; the API (pieces, old whole clips, bad pieces, slow motion over 90 s, captions for pieces with the cut sound's length, sound probed once per clip, list limits); the chat (pieces checked and filled in, `[]`, impossible cuts explained, kept texts must fit, the prompt shows the pieces, deleted-clip fallback); one `live` test with the real Claude.
  - `test_size_quality.py`: fit and fill checked pixel by pixel on real videos from a wide red | green | blue clip (fill keeping left / centre / right shows only that colour at seven spots across the screen, corners included, so no black bars; fit shows bars and all three colours; pictures fill; fit and fill side by side; odd sizes like 1080x1919 and 2x2 always give 1080x1920), Smaller and Smallest files really smaller on a busy clip (each step under 80% of the one before), the FFmpeg command for each file size, API checks and messages, the chat's fill and file size, what the chat is told (an unknown file size from the page becomes best), summaries with "where"; two `live` tests: the real Claude keeps a dog on the right in view and picks a smaller file, and says "right" for a picture with a red square on its right.
  - `test_clip_summary.py`: pictures (count, size, cap, picture = 1), word lines, tidying Claude's answer, `describe`, what is sent to Claude (a fake Anthropic client), and the watcher through the API with a pretend Claude: done, waiting/watching, pictures and silent clips not listened to, music not looked at, no key + Try again, failures, the download note, deleting while waiting or looking, resume on start (also a damaged summary), a failed save, the chat prompt including summaries; one `live` test with the real speech model and Claude.
  - Shared helpers in `tests/conftest.py`: `make_test_app(tmp_path, ...)` (the real app with every store in tmp_path, and a watcher with `PretendSummarizer` + `pretend_listener`), `upload(client, path)`, `wait_for(client, address)`, `wait_until_seen(watcher)`. An autouse fixture blocks the real Claude and speech model for clips in every test not marked `live`, even in apps made with `create_app` directly.
- **Frontend:** `cd frontend && npm test` (106 tests, including fit/fill and Keep on the piece cards, the File size menu (sent with the video, set by the chat, told to the chat), captions still fitting after choosing fill, the reload note when the backend's version changes, the Pieces tab (whole clips at first; trim, speed, reuse, move, remove, Use whole clips; sent pieces; the timeline; arrows off while cut; deleted clips; the chat's cuts and `[]`; captions stale after a cut but still fitting after a chat cut with an odd clip length; the chat told when going back), the clip status lines, polling until seen, Try again and the privacy note, including the whole chat flow: settings sent, reply and notes, history, clips saved in the new order before the video starts, find the words without a video; and the player: opens when ready, Save link, Close/Esc/outside click, Tab trap, after a refresh, a video the chat made; Vitest + Testing Library; a fake XMLHttpRequest drives upload progress; a pretend backend answers fetch). Also run `npm run lint` and `npm run build` (the build does the TypeScript check).

### Scripts

- Docker: `start-windows.ps1` / `stop-windows.ps1`; Mac and Linux scripts share `scripts/docker-start.sh` and `scripts/docker-stop.sh`. The container is `short-video-editor` on `127.0.0.1:8000`, with `data/` mounted at `/app/data`.
- Without Docker: `start-local.ps1` / `start-local.sh` build the page, `uv sync`, and start uvicorn on `127.0.0.1:8000`. They keep the process id in `.run/` (git-ignored), check the id is really the app before acting, refuse to start if port 8000 is busy, and only report "running" once the app answers. Messages go to `.run/backend.log` / `.run/backend-errors.log`.

### Working notes (learned while building)

- **The user's own files are in `data/`.** The user uses the app between features. When testing the real app, upload your own test files, delete only the ids you uploaded, and never clear `data/uploads`, `data/outputs` or `data/models`. Before stopping a running app or container, check whether the user started it, and ask.
- **The user may have the app running** (Docker container `short-video-editor` on `data/`, port 8000) while a loop runs: leave it alone. Test on other ports instead: without Docker run `uv run uvicorn app.main:app --port 8001` in `backend/` with `DATA_DIR=<project>/.ralph/testdata` (Start-Process, hidden, output to files; stop it with `taskkill /T` on its id); with Docker build a separate image (`docker build -t short-video-editor-test .`) and run `--name svedit-test -p 127.0.0.1:8002:8000 -v <project>/.ralph/testdata-docker:/app/data`, then `docker rm -f svedit-test` and `docker rmi short-video-editor-test`. A script that drives the API like the page (key from `.env`, never printed) is quick and repeatable.
- **"It's not working" after an update: check the browser tab first.** A tab opened before the app restarted runs the old page. Read the container's log (`docker logs short-video-editor`: were videos made after each chat reply?), measure the newest videos in `data/outputs` (read only), and repeat the request on a test app. To drive the real page without installing anything, start Edge headless with `--remote-debugging-port` and talk to it from a Node script over the DevTools WebSocket (Node has `WebSocket` built in); type with `Input.insertText` into `#chat-input`.
- **Commit messages:** PowerShell 5.1 `Set-Content -Encoding utf8` writes an invisible BOM at the start of the file, which ends up in the commit title. Use a bash heredoc (`git commit -F - <<'EOF'`) or `git commit -m` instead. Never leave a bare `cat > file` in a command: it waits for input forever.
- **Since NOED-12, starting the app on `data/` sends the user's clips to Claude** (every clip with no summary is looked at). When testing alone, start it on a separate folder: `DATA_DIR=<project>/.ralph/testdata` before `scripts/start-local.ps1`, or `docker run ... -v <project>/.ralph/testdata-docker:/app/data short-video-editor`, and save the `.env` key through `POST /api/key` (never printed).
- **PowerShell 5.1 mangles quotes in arguments to programs.** Use `git commit -F <file>` for commit messages, `gh pr create --body-file <file>` for PR text, and script files instead of `python -c` or `sh -c` with quotes. `gh ... --jq` with quotes also breaks; pipe to `ConvertFrom-Json` instead.
- **`git push` can hang forever from a tool:** Git's credential helper tries to open a sign-in window nobody sees. Push with `GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never timeout 90 git push ...`; it then uses the saved GitHub login and goes through.
- **Starting the local app from a tool can hang the tool** (the hidden backend keeps the output pipe open). Run the start script with `Start-Process ... -RedirectStandardOutput <file> -PassThru` and `.WaitForExit()`, or in the background.
- **Docker Desktop sometimes stops** on this PC; the start script then says "Docker is not running". A first `docker build` can also fail once on a network hiccup; building again works.
- **Frontend test timing:** the "busy" state reaches the file list one render later, so tests check it with `waitFor`.
- **Tabs hide things:** only the open tab's settings are on screen. Anything the user must see whatever tab is open (errors, caption problems, captions being left out) goes in the bottom bar too.

## Development process

When instructed to build a feature:

1. Use your Atlassian tools to read the feature instructions from Jira
2. Develop the feature. Do not skip any step from the feature-dev 7 step process
3. Thoroughly test the feature with unit tests and integration tests, and fix any issues
4. Submit a PR using your GitHub tools

How this has been done for every feature so far:

- **Jira:** site `ikramsworkspace-09a3afb7.atlassian.net`, project `NOED`. Move the issue to **In Progress** when starting (transition id `21`) and to **Done** when the PR is open (transition id `31`).
- **Git:** start from an up-to-date `main` (check the previous PR is merged first), work on a branch named `feature/NOED-<n>-<short-name>`, and open a PR into `main` on `github.com/ikramkakaroffical-cpu/short-video-editor`. The user reviews and merges.
- **Every feature:** test the real app both ways (with Docker and without), run the 3 code reviewers, and update this CLAUDE.md ("Current state") and the README (and `docs/GUIDE.md`) in the same PR.
- **Before committing:** check that no `.env`, `data/`, `.run/`, `.ralph/`, key or model files are staged. Never commit `screenshot.png` (the user's own file in the root): stage files by name, never `git add -A`.

### Working in autonomous mode (Ralph loop + YOLO)

From NOED-12 on, the user may build a feature in a loop that runs on its own: the **ralph-loop** plugin (`/ralph-loop "<task>" --max-iterations N --completion-promise "DONE"`, stop with `/cancel-ralph`) or the built-in `/goal`, often with **YOLO** (`claude --dangerously-skip-permissions`: no permission prompts at all).

**In a loop, the normal "wait for the user" rules change:**
- The loop's task text naming a Jira issue counts as the user saying "go on implement it". Work only on that issue.
- Don't stop to wait for "next" between steps. Questions the user would normally answer: use the decisions in the Jira issue; if something is still open, pick the recommended/simplest option and list it under "Decisions I made" in the PR description.
- Keep notes for the next round in `.ralph/progress.md` (git-ignored): what is done, what is next, what failed. Read it (and `git log`) at the start of every round.
- Still follow the whole process: feature-dev steps, tests, test the real app both ways, the 3 code reviewers (fix what they find), CLAUDE.md and README, PR, Jira Done.
- Only write the completion word (e.g. `DONE`) when all of that is really finished and every test passes. Never write it to escape the loop.

**Hard rules, even in YOLO mode (no one is asked, so these are the only brakes):**
- **The user's files:** never delete, move or overwrite anything in `data/uploads`, `data/outputs`, `data/models` or `data/api_key.json`. Test with your own uploads and delete only the ids you created (and only the videos you made).
- **Git:** never merge a PR, never push to `main`, never force-push, never rewrite or delete branches, never `git reset --hard` or `git clean` on files you didn't create. Work on `feature/NOED-<n>-<name>` and stop at "PR opened".
- **Secrets:** never print, log or commit the API key or `.env`; run the secret check before every commit.
- **The PC:** stay inside this project folder. No system installs, no changes outside the repo (other course folders are on the same Desktop), no changing Claude Code settings or permissions.
- **Jira:** only move the loop's own issue (In Progress `21` at start, Done `31` when the PR is open). Don't create, edit or start other issues.
- **The app:** the loop may start/stop the app (local or Docker) to test it; leave it running at the end and say which way.
- If a rule would be broken to go on, stop, write why in `.ralph/progress.md` and in the reply, and don't write the completion word.

**Before a YOLO run, the user should:** merge the previous PR, make a copy of `data/` somewhere safe, and start with a low `--max-iterations` (for example 5) to see the cost of one round.

## AI design

When writing code to make calls to LLMs, use your llm-call skill to call the `claude-sonnet-5-5` model with the Anthropic Python SDK.
You should use Structured Outputs so that the chat reply can be turned into an edit plan: the order of clips, the transition between each pair, the text items with their style and timing, and the music track.
The AI never runs FFmpeg itself. It only returns the edit plan. The backend checks the plan and runs it.

Note: the llm-call skill's example code uses `claude-opus-5-5`; for this project use `claude-sonnet-5-5` as stated above. This is built (NOED-7): see "Chat decisions" under "Current state".

The user enters their own Claude API key on the first screen. Save it in the data/ folder on their PC. Never commit it and never log it.
For development there is a CLAUDE_API_KEY in the .env file in the project root.

## Video design

- All video and audio work is done by FFmpeg, called from the backend.
- Every output is an MP4 in the Shorts shape: 1080x1920, 30 fps, H.264 video, AAC audio.
- Clips of other shapes are scaled and padded to fit, or (when the user or the chat chooses "fill" for a piece) zoomed in and cropped to fill the screen, keeping the left, centre or right in view. They are never stretched.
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
- The README must explain both ways step by step: what to install, how to start, how to stop, and where to open the app. Keep it short and for newcomers (it is what people see on GitHub); every detail (each setting, the chat, every message, developers) goes in `docs/GUIDE.md`. When a feature changes what the user sees, update both.
- The backend should be in backend/ and be a uv project, using FastAPI.
- The frontend should be in frontend/ and use Next.js.
- There is no database and no sign in. This is a single user app on one PC.
- The data/ folder holds uploads, outputs, the speech model and the saved key. With Docker it is mounted into the container so it stays after a restart. Without Docker the backend uses the same folder directly. It is in .gitignore.
- The frontend is statically built (`output: "export"` in `frontend/next.config.ts`) and served by FastAPI, so the whole app is one program at one address.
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

Clean, modern, dark navy with subtle frosted glass (chosen by the user on 2026-12-09: "clean modern, glass buttons, easy to read"; they picked dark navy + blue, subtle glass and slightly bigger text). All values are variables at the top of `frontend/app/globals.css`.

- Background: `#0b1020` (deep navy), with one faint blue light from the top left (two very soft radial gradients of the accent) so the glass has something to frost
- Panel: navy glass `rgba(23, 32, 58, 0.62)` with `backdrop-filter: blur(18px) saturate(140%)` (`--glass`), a thin light top edge (`--edge`) and a soft shadow (`--lift`); browsers without blur get solid `#161f38`
- Accent Blue: `#5b8cff` (buttons and links)
- Text: `#eef2fb`
- Gray Text: `#a6b0c6` (stronger than before, for easy reading)
- Error Text: `#ff6b6b` (error messages only)
- Border: `rgba(166, 184, 230, 0.14)` (faint lines around panels and inputs)
- Boxes you type in, previews and small hints: a dark well `rgba(6, 10, 22, 0.55)` (`--field`)

Buttons are glass: the main ones (`.button`: Make video, Send, Save key, Find the words, Choose files, Save video) are blue glass (a light-to-deeper blue gradient of the accent, a bright top edge and a soft blue glow, a little brighter on hover); the others (`.button.secondary`: + Add files, Close) are clear glass. Links (Change key, + Add text…) stay plain blue text. Text is about 10% bigger than the browser's usual size (`html { font-size: 110% }`, body `0.9375rem`, line height 1.55), so the settings area is a little taller (`--settings-height` 400 px, 300 px on short windows). `color-scheme: dark` makes dropdown lists open dark.

Also allowed (chosen by the user, like professional editing apps):
- Accent blue also marks the brand (the logo mark), the clip blocks on the timeline, the selected tab (a small piece of blue glass), and a soft glow around the box being typed in.
- Error red also shows on the delete ✕ when pointed at, and on the "!" hint of a tab that needs attention.
- Hover and selected backgrounds are see-through tints of these colours (`--accent-soft`, `--hover`), never new colours.
