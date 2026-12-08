"""Captions from the voice: the words people say, with their timing, shown a
few words at a time.

The speech is turned into words on the user's own PC with faster-whisper (the
"base" model, on the processor, no graphics card needed). No sound is sent
anywhere and no second key is needed. The model is downloaded once, the first
time captions are used, into data/models/.
"""

import math
import threading
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from app.config import MODELS_DIR
from app.text import STYLES, layout, tidy

MODEL_NAME = "base"
MODEL_DOWNLOAD_MB = 145  # told to the user while it downloads

MAX_WORDS = 3  # words per caption
PAUSE_SECONDS = 0.6  # a silence this long starts a new caption
SENTENCE_ENDS = (".", "?", "!")
MIN_SHOW_SECONDS = 0.3  # a caption is shown at least this long
LINGER_SECONDS = 0.3  # a caption stays this long after its last word, before a pause
MAX_CAPTIONS = 1000


class Caption(BaseModel):
    text: str
    start: float
    end: float


@dataclass
class Word:
    text: str
    start: float
    end: float


# --- grouping words into captions ---

def group_words(words: list[Word]) -> list[Caption]:
    """Put words into captions of up to MAX_WORDS. A caption also ends at a
    pause or the end of a sentence. Captions follow on from each other without
    a flicker, unless there is a pause between them."""
    groups: list[list[Word]] = []
    for word in words:
        current = groups[-1] if groups else None
        if (
            current is None
            or len(current) >= MAX_WORDS
            or word.start - current[-1].end >= PAUSE_SECONDS
            or current[-1].text.endswith(SENTENCE_ENDS)
        ):
            groups.append([word])
        else:
            current.append(word)

    result = []
    for i, group in enumerate(groups):
        start, end = group[0].start, group[-1].end
        following = groups[i + 1][0].start if i + 1 < len(groups) else None
        if following is not None and following - end < PAUSE_SECONDS:
            end = following  # stay up until the next caption appears
        else:
            end += LINGER_SECONDS
        end = max(end, start + MIN_SHOW_SECONDS)
        if following is not None:
            end = min(end, following)  # never on screen together with the next one
        result.append(Caption(text=" ".join(w.text for w in group), start=start, end=end))
    return result


# --- listening (faster-whisper) ---

_model = None
_model_lock = threading.Lock()
# One listening at a time: finding captions and looking at a new clip can both
# want the speech model at once.
_listen_lock = threading.Lock()


def model_is_downloaded() -> bool:
    """True if the speech model is already on this PC."""
    return any(MODELS_DIR.glob(f"**/*faster-whisper-{MODEL_NAME}*/**/model.bin"))


def _get_model():
    """Load the speech model once (downloading it the first time)."""
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel  # slow to import: only when needed

            MODELS_DIR.mkdir(parents=True, exist_ok=True)
            _model = WhisperModel(
                MODEL_NAME, device="cpu", compute_type="int8", download_root=str(MODELS_DIR)
            )
        return _model


def _read_wav(sound: Path):
    """The samples of a 16 kHz mono 16-bit WAV (as made by render_audio), as
    numbers from -1 to 1. Read directly, so faster-whisper doesn't need its
    own audio decoder (whose versions don't always match)."""
    import numpy as np

    with wave.open(str(sound), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
            raise ValueError("the sound must be 16 kHz mono 16-bit")
        frames = wav.readframes(wav.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def listen(sound: Path, on_progress: Callable[[float], None]) -> tuple[str | None, list[Word]]:
    """Turn the speech in a 16 kHz mono WAV file into words with timings.
    Returns (language code, words). Words is empty if there was no speech."""
    with _listen_lock:
        model = _get_model()
        segments, info = model.transcribe(_read_wav(sound), word_timestamps=True, vad_filter=True)
        words = []
        for segment in segments:  # segments are worked out one by one as we read them
            for word in segment.words or []:
                text = word.word.strip()
                if text:
                    words.append(Word(text, word.start, word.end))
            if info.duration:
                on_progress(min(1.0, segment.end / info.duration))
    return (info.language if words else None), words


# --- checking captions before they are drawn ---

def check_captions(lines: list[Caption], style: str, video_seconds: float) -> list[Caption]:
    """Tidy and check captions (which the user may have corrected). Captions the
    user emptied are left out. Raises ValueError with a message for the user."""
    if style not in STYLES:
        raise ValueError(f"Caption styles can only be: {', '.join(STYLES)}.")
    if len(lines) > MAX_CAPTIONS:
        raise ValueError(f"There can be up to {MAX_CAPTIONS} captions.")
    cleaned = []
    for caption in lines:
        words = tidy(caption.text)
        if not words:
            continue
        if not (math.isfinite(caption.start) and math.isfinite(caption.end)):
            raise ValueError(f'The times for the caption "{words[:30]}" must be numbers of seconds.')
        start, end = max(0.0, caption.start), min(caption.end, video_seconds)
        if start >= video_seconds or end <= start:
            continue  # nothing of it would be seen (e.g. captions from older clips)
        layout(words, STYLES[style])  # raises if a corrected caption is too long to fit
        cleaned.append(Caption(text=words, start=start, end=end))
    return cleaned
