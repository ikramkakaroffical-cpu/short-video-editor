"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  clipsKey,
  findCaptions,
  getCaptionJob,
  getVideoJob,
  isListening,
  startVideo,
  videoUrl,
  type CaptionJob,
  type UploadList,
  type UploadedFile,
  type VideoJob,
} from "@/lib/api";
import { formatDuration, videoSeconds } from "@/lib/format";
import { usePolling } from "@/lib/usePolling";
import CaptionsEditor, { toCaptionRows, type CaptionRow } from "./CaptionsEditor";
import MusicPicker from "./MusicPicker";
import TextItemsEditor, { toTextItems, type TextRow } from "./TextItemsEditor";

// The video settings in tabs (text, captions, music, transition) and a bar that
// always shows the video's length and the Make video button. Joins the clips
// and pictures in list order. (Later the chat will fill in the same settings.)

// Friendly names for the styles the backend offers (keep in step with
// TRANSITIONS in backend/app/render.py; a new one shows its raw name).
const LABELS: Record<string, string> = {
  none: "No transition (straight cut)",
  fade: "Fade",
  dissolve: "Dissolve",
  slideleft: "Slide left",
  wipeleft: "Wipe left",
};
const SHORT_LABELS: Record<string, string> = { none: "Cut", slideleft: "Slide", wipeleft: "Wipe" };

const TABS = ["text", "captions", "music", "transition"] as const;
type Tab = (typeof TABS)[number];
const TAB_NAMES: Record<Tab, string> = {
  text: "Text",
  captions: "Captions",
  music: "Music",
  transition: "Transition",
};

type Props = {
  clips: UploadedFile[]; // clips and pictures, in order (no music)
  settings: UploadList; // the backend's transitions, text styles and limits
  onBusyChange: (busy: boolean) => void;
};

export default function MakeVideoBar({ clips, settings, onBusyChange }: Props) {
  const [tab, setTab] = useState<Tab>("text");
  const [transition, setTransition] = useState("fade");
  const [textRows, setTextRows] = useState<TextRow[]>([]);
  const [job, setJob] = useState<VideoJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [captionJob, setCaptionJob] = useState<CaptionJob | null>(null);
  const [captionRows, setCaptionRows] = useState<CaptionRow[]>([]);
  const [captionStyle, setCaptionStyle] = useState("clean");
  const [chosenSong, setChosenSong] = useState("");
  const [musicLevel, setMusicLevel] = useState(settings.default_music_level);
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});

  const songs = settings.files.filter((f) => f.kind === "music");
  // If the chosen song was deleted, there is no music.
  const songId = songs.some((s) => s.id === chosenSong) ? chosenSong : "";

  const running = job?.state === "running";
  const listening = isListening(captionJob);
  const plan = {
    clips: clips.map((c) => c.id),
    transitions: Array(Math.max(0, clips.length - 1)).fill(transition),
  };
  // Captions only fit the clips and transitions they were found for.
  const captionsStale =
    captionRows.length > 0 && captionJob !== null && clipsKey(captionJob) !== clipsKey(plan);
  // Shown in whole seconds cut down (19.6 s -> 0:19), the way video players show it.
  const length = videoSeconds(
    clips.map((c) => c.seconds),
    transition,
    settings.transition_seconds
  );

  // After a page refresh, pick up work still in progress. (Older finished
  // results are not shown again: the files may have changed since.)
  useEffect(() => {
    getVideoJob()
      .then((j) => j.state === "running" && setJob(j))
      .catch((e: Error) => setError(e.message));
    getCaptionJob()
      .then((j) => isListening(j) && setCaptionJob(j))
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    onBusyChange(running || listening);
  }, [running, listening, onBusyChange]);

  const onVideoAnswer = useCallback((j: VideoJob) => {
    setJob(j);
    setError(null); // the backend answered, so an older error no longer applies
  }, []);
  const onCaptionAnswer = useCallback((j: CaptionJob) => {
    setCaptionJob(j);
    setError(null);
    if (j.state === "done") setCaptionRows(toCaptionRows(j.captions));
  }, []);
  usePolling(running, getVideoJob, onVideoAnswer, setError);
  usePolling(listening, getCaptionJob, onCaptionAnswer, setError);

  async function findWords() {
    setError(null);
    try {
      const started = await findCaptions(plan);
      setCaptionRows([]); // only now: a refused search keeps the user's corrections
      setCaptionJob(started);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function make() {
    setError(null);
    try {
      const captions =
        captionRows.length && !captionsStale
          ? {
              style: captionStyle,
              lines: captionRows.map(({ text, start, end }) => ({ text, start, end })),
            }
          : undefined;
      const music = songId ? { id: songId, volume: musicLevel } : undefined;
      setJob(await startVideo({ ...plan, texts: toTextItems(textRows), captions, music }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  // A small hint on each tab showing what is set there.
  const hints: Record<Tab, string | null> = {
    text: textRows.length ? String(textRows.length) : null,
    captions: listening ? "…" : captionRows.length && !captionsStale ? String(captionRows.length) : null,
    music: songId ? "On" : null,
    transition: SHORT_LABELS[transition] ?? LABELS[transition] ?? transition,
  };

  // Left/right arrow keys move between tabs.
  function handleTabKey(event: KeyboardEvent) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const step = event.key === "ArrowRight" ? 1 : -1;
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length];
    setTab(next);
    tabRefs.current[next]?.focus();
  }

  return (
    <div className="make-video">
      <div className="tabs" role="tablist" aria-label="Video settings" onKeyDown={handleTabKey}>
        {TABS.map((t) => (
          <button
            key={t}
            ref={(el) => {
              tabRefs.current[t] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${t}`}
            aria-selected={tab === t}
            aria-controls={`panel-${t}`}
            tabIndex={tab === t ? 0 : -1}
            className="tab"
            onClick={() => setTab(t)}
          >
            {TAB_NAMES[t]}
            {hints[t] && <span className="tab-hint">{hints[t]}</span>}
          </button>
        ))}
      </div>

      <div className="tab-panel" role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "text" && (
          <TextItemsEditor
            rows={textRows}
            onChange={setTextRows}
            styles={settings.text_styles}
            maxChars={settings.max_text_chars}
            maxItems={settings.max_text_items}
            disabled={running}
          />
        )}
        {tab === "captions" && (
          <CaptionsEditor
            job={captionJob}
            rows={captionRows}
            onRowsChange={setCaptionRows}
            style={captionStyle}
            onStyleChange={setCaptionStyle}
            styles={settings.text_styles}
            stale={captionsStale}
            canFind={clips.length > 0}
            onFind={findWords}
            disabled={running}
          />
        )}
        {tab === "music" && (
          <MusicPicker
            songs={songs}
            songId={songId}
            onSongChange={setChosenSong}
            level={musicLevel}
            onLevelChange={setMusicLevel}
            levels={settings.music_levels}
            disabled={running}
          />
        )}
        {tab === "transition" && (
          <div className="field">
            <label htmlFor="transition">Between clips</label>
            <select
              id="transition"
              value={transition}
              onChange={(e) => setTransition(e.target.value)}
              disabled={running}
            >
              {settings.transitions.map((t) => (
                <option key={t} value={t}>
                  {LABELS[t] ?? t}
                </option>
              ))}
            </select>
            <p className="hint">Each transition takes half a second.</p>
          </div>
        )}
      </div>

      <footer className="make-bar">
        <div className="make-row">
          <p className="video-length">
            <span className="muted">Video length</span>
            <strong>{clips.length ? formatDuration(Math.floor(length)) : "–"}</strong>
          </p>
          <button
            type="button"
            className="button"
            onClick={make}
            disabled={running || listening || clips.length === 0}
          >
            Make video
          </button>
        </div>

        {clips.length === 0 && (
          <p className="hint">Upload a clip or picture to make a video.</p>
        )}
        {running && (
          <div className="make-progress">
            <p className="small">Making your video… {Math.round(job.progress * 100)}%</p>
            <progress value={job.progress} max={1} aria-label="Making your video" />
          </div>
        )}
        {job?.state === "done" && job.video && (
          <p className="small ready">
            Your video is ready.{" "}
            <a href={videoUrl(job.video)} target="_blank" rel="noreferrer">
              Open video
            </a>
          </p>
        )}
        {(error || job?.state === "failed") && (
          <p className="error small" role="alert">
            {error ?? job?.message}
          </p>
        )}
      </footer>
    </div>
  );
}
