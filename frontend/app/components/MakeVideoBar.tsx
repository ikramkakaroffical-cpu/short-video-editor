"use client";

import { useCallback, useEffect, useState } from "react";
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
import { usePolling } from "@/lib/usePolling";
import CaptionsEditor, { toCaptionRows, type CaptionRow } from "./CaptionsEditor";
import MusicPicker from "./MusicPicker";
import TextItemsEditor, { toTextItems, type TextRow } from "./TextItemsEditor";

// Joins the clips and pictures in list order, with one transition style for
// every join, plus any text, captions and music. (Later the chat will do this itself.)

// Friendly names for the styles the backend offers (keep in step with
// TRANSITIONS in backend/app/render.py; a new one shows its raw name).
const LABELS: Record<string, string> = {
  none: "No transition (straight cut)",
  fade: "Fade",
  dissolve: "Dissolve",
  slideleft: "Slide left",
  wipeleft: "Wipe left",
};

type Props = {
  clips: UploadedFile[]; // clips and pictures, in order (no music)
  settings: UploadList; // the backend's transitions, text styles and limits
  onBusyChange: (busy: boolean) => void;
};

export default function MakeVideoBar({ clips, settings, onBusyChange }: Props) {
  const [transition, setTransition] = useState("fade");
  const [textRows, setTextRows] = useState<TextRow[]>([]);
  const [job, setJob] = useState<VideoJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [captionJob, setCaptionJob] = useState<CaptionJob | null>(null);
  const [captionRows, setCaptionRows] = useState<CaptionRow[]>([]);
  const [captionStyle, setCaptionStyle] = useState("clean");
  const [chosenSong, setChosenSong] = useState("");
  const [musicLevel, setMusicLevel] = useState(settings.default_music_level);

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

  return (
    <div className="make-video" aria-label="Make video">
      <TextItemsEditor
        rows={textRows}
        onChange={setTextRows}
        styles={settings.text_styles}
        maxChars={settings.max_text_chars}
        maxItems={settings.max_text_items}
        disabled={running}
      />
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
      <MusicPicker
        songs={songs}
        songId={songId}
        onSongChange={setChosenSong}
        level={musicLevel}
        onLevelChange={setMusicLevel}
        levels={settings.music_levels}
        disabled={running}
      />
      <div className="row-controls">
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
        <button
          type="button"
          className="button"
          onClick={make}
          disabled={running || listening || clips.length === 0}
        >
          Make video
        </button>
      </div>

      {clips.length === 0 && <p className="small muted">Upload a clip or picture to make a video.</p>}

      {running && (
        <div>
          <p className="small">Making your video… {Math.round(job.progress * 100)}%</p>
          <progress value={job.progress} max={1} aria-label="Making your video" />
        </div>
      )}
      {job?.state === "done" && job.video && (
        <p className="small">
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
    </div>
  );
}
