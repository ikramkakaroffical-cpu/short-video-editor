"""Joins clips and pictures into one tall Shorts video with FFmpeg.

The input is an edit plan: the clips in order, and one transition for each
join between two clips. (The chat will fill in the same plan in a later step.)
Everything happens in a single FFmpeg run:
  1. each clip is fitted inside 1080x1920 (scaled and padded with black, never
     stretched), set to 30 fps, and cut to its measured length;
  2. pictures become still clips of PICTURE_SECONDS;
  3. clips without sound get silence, so sound and picture stay in step;
  4. neighbouring clips are joined with an xfade transition (sound is blended
     with acrossfade), or simply placed one after the other for "none";
  5. any text items are drawn on top (see text.py);
  6. the result is encoded as H.264 video + AAC audio in an MP4.
"""

import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from app.text import FONT_FILE, TextItem, text_files, text_filters

WIDTH, HEIGHT, FPS = 1080, 1920, 30
SAMPLE_RATE = 48000

# The transitions the app offers (FFmpeg xfade names), and how long they take.
TRANSITIONS = ["none", "fade", "dissolve", "slideleft", "wipeleft"]
TRANSITION_SECONDS = 0.5


class RenderError(Exception):
    """FFmpeg could not make the video."""


@dataclass
class Clip:
    path: Path
    kind: str  # "video" or "picture"
    seconds: float  # how long it lasts in the finished video
    has_audio: bool


def check_plan(clip_count: int, transitions: list[str]) -> None:
    """Raise ValueError, with a message for the user, if the plan can't be made."""
    if clip_count == 0:
        raise ValueError("Please upload at least one clip or picture first.")
    if len(transitions) != clip_count - 1:
        raise ValueError("There must be one transition between each two clips.")
    if any(t not in TRANSITIONS for t in transitions):
        raise ValueError(f"Transitions can only be: {', '.join(TRANSITIONS)}.")


def overlap(before: Clip, after: Clip, transition: str) -> float:
    """How many seconds two clips overlap during a transition. A transition
    never takes more than half of either clip, so very short clips still work."""
    if transition == "none":
        return 0.0
    return min(TRANSITION_SECONDS, before.seconds / 2, after.seconds / 2)


def total_seconds(clips: list[Clip], transitions: list[str]) -> float:
    """Length of the finished video: all clips, minus the overlaps."""
    overlaps = sum(overlap(a, b, t) for a, b, t in zip(clips, clips[1:], transitions))
    return sum(c.seconds for c in clips) - overlaps


def _inputs(clips: list[Clip]) -> list[str]:
    args = []
    for clip in clips:
        if clip.kind == "picture":
            # Repeat the one picture frame for the whole clip length.
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{clip.seconds:.3f}"]
        args += ["-i", str(clip.path)]
    return args


def _prepare(i: int, clip: Clip) -> list[str]:
    """Filters that turn input i into a standard video [v{i}] and sound [a{i}]."""
    seconds = f"{clip.seconds:.3f}"
    video = (
        f"[{i}:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
        f"fps={FPS},format=yuv420p,"
        # If the picture track ends early, hold the last frame; then cut to length.
        f"tpad=stop_mode=clone:stop_duration={seconds},"
        f"trim=duration={seconds},setpts=PTS-STARTPTS[v{i}]"
    )
    if clip.has_audio:
        audio = (
            f"[{i}:a]aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo,"
            f"apad,atrim=duration={seconds},asetpts=PTS-STARTPTS[a{i}]"
        )
    else:
        audio = (
            f"anullsrc=channel_layout=stereo:sample_rate={SAMPLE_RATE},"
            f"atrim=duration={seconds}[a{i}]"
        )
    return [video, audio]


def _join(clips: list[Clip], transitions: list[str], with_video: bool = True):
    """Filters that join all clips. Returns (filters, video label, sound label,
    length in seconds). With with_video=False only the sound is joined."""
    check_plan(len(clips), transitions)

    filters = []
    for i, clip in enumerate(clips):
        video_filter, audio_filter = _prepare(i, clip)
        filters += [video_filter, audio_filter] if with_video else [audio_filter]

    video, audio = "v0", "a0"
    length = clips[0].seconds
    for i in range(1, len(clips)):
        transition = transitions[i - 1]
        joined_video, joined_audio = f"vj{i}", f"aj{i}"
        if transition == "none":
            # concat changes the video's internal clock; xfade needs both inputs
            # on the same clock, so set it back to 1/30 for any transition after.
            if with_video:
                filters.append(
                    f"[{video}][v{i}]concat=n=2:v=1:a=0,settb=1/{FPS}[{joined_video}]"
                )
            filters.append(f"[{audio}][a{i}]concat=n=2:v=0:a=1[{joined_audio}]")
            length += clips[i].seconds
        else:
            seconds = overlap(clips[i - 1], clips[i], transition)
            start = length - seconds  # the transition starts this far into the video
            if with_video:
                filters.append(
                    f"[{video}][v{i}]xfade=transition={transition}:"
                    f"duration={seconds:.3f}:offset={start:.3f}[{joined_video}]"
                )
            filters.append(f"[{audio}][a{i}]acrossfade=d={seconds:.3f}[{joined_audio}]")
            length += clips[i].seconds - seconds
        video, audio = joined_video, joined_audio
    return filters, video, audio, length


def build_audio_command(clips: list[Clip], transitions: list[str], output: Path) -> list[str]:
    """FFmpeg command that makes only the joined sound, as a 16 kHz mono WAV
    (what the speech recogniser needs). Its timing matches the finished video."""
    filters, _, audio, length = _join(clips, transitions, with_video=False)
    return [
        "ffmpeg", "-y", "-v", "error", "-nostats",
        *_inputs(clips),
        "-filter_complex", ";".join(filters),
        "-map", f"[{audio}]", "-t", f"{length:.3f}",
        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", str(output),
    ]


def render_audio(clips: list[Clip], transitions: list[str], output: Path) -> None:
    """Make the joined sound at `output` (see build_audio_command). Raises RenderError."""
    clips = [replace(clip, path=clip.path.resolve()) for clip in clips]
    try:
        result = subprocess.run(
            build_audio_command(clips, transitions, output),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RenderError(f"could not make the sound: {error}") from None
    if result.returncode != 0:
        output.unlink(missing_ok=True)
        raise RenderError(result.stderr.strip()[-2000:] or "FFmpeg failed")


def build_command(
    clips: list[Clip],
    transitions: list[str],
    output: Path,
    texts: Sequence[TextItem] = (),
) -> list[str]:
    """The full FFmpeg command for this edit plan. With texts, FFmpeg must run
    in a folder holding the font and the text files (render() sets this up)."""
    filters, video, audio, length = _join(clips, transitions)

    if texts:
        filters.append(f"[{video}]{','.join(text_filters(list(texts)))}[vtext]")
        video = "vtext"

    return [
        "ffmpeg", "-y", "-v", "error", "-nostats", "-progress", "pipe:1",
        *_inputs(clips),
        "-filter_complex", ";".join(filters),
        "-map", f"[{video}]", "-map", f"[{audio}]",
        # Never longer than planned, even if a file lied about its length.
        "-t", f"{length:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-ar", str(SAMPLE_RATE), "-ac", "2",
        "-movflags", "+faststart",  # lets a browser start playing at once
        "-f", "mp4", str(output),
    ]


def render(
    clips: list[Clip],
    transitions: list[str],
    output: Path,
    on_progress: Callable[[float], None] = lambda fraction: None,
    texts: Sequence[TextItem] = (),
) -> None:
    """Make the video at `output`. Reports progress from 0 to 1.
    Raises RenderError if FFmpeg fails; no half-made file is left behind."""
    length = total_seconds(clips, transitions)
    clips = [replace(clip, path=clip.path.resolve()) for clip in clips]
    # FFmpeg runs inside a temporary folder holding the text files and font,
    # so the command can name them without Windows drive letters (which
    # FFmpeg's filter syntax handles badly). Clip and output paths are absolute.
    # FFmpeg's warnings go to a temporary file, not a pipe: if a damaged clip
    # made it print a lot, a full pipe would freeze FFmpeg (and this app).
    with (
        tempfile.TemporaryDirectory() as workdir,
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as errors,
    ):
        if texts:
            shutil.copyfile(FONT_FILE, Path(workdir) / "font.ttf")
            for name, words in text_files(list(texts)).items():
                (Path(workdir) / name).write_text(words, encoding="utf-8")
        command = build_command(clips, transitions, output.resolve(), texts)
        # Give FFmpeg its filter graph in a file: with many captions it can be
        # longer than Windows allows for a whole command (about 32,000 characters).
        # (-filter_complex_script works on both FFmpeg 5.1 in Docker and newer.)
        at = command.index("-filter_complex")
        (Path(workdir) / "graph.txt").write_text(command[at + 1], encoding="utf-8")
        command[at:at + 2] = ["-filter_complex_script", "graph.txt"]
        try:
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=errors, cwd=workdir,
                text=True, encoding="utf-8", errors="replace",
            )
        except OSError as error:
            raise RenderError(f"could not start FFmpeg: {error}") from None
        try:
            # With "-progress pipe:1", FFmpeg writes lines like "out_time_us=1500000".
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and length > 0:
                    on_progress(min(1.0, int(value) / 1_000_000 / length))
            failed = process.wait() != 0
        finally:
            if process.poll() is None:  # something went wrong above: stop FFmpeg
                process.kill()
                process.wait()
        if failed:
            output.unlink(missing_ok=True)
            errors.seek(0)
            raise RenderError(errors.read().strip()[-2000:] or "FFmpeg failed")
    on_progress(1.0)
