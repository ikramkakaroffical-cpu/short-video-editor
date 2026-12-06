"use client";

import { useEffect, useState } from "react";
import {
  getVideoJob,
  startVideo,
  videoUrl,
  type UploadList,
  type UploadedFile,
  type VideoJob,
} from "@/lib/api";
import TextItemsEditor, { toTextItems, type TextRow } from "./TextItemsEditor";

// Joins the clips and pictures in list order, with one transition style for
// every join. (Later the chat will choose a style for each join itself.)

// Friendly names for the styles the backend offers (keep in step with
// TRANSITIONS in backend/app/render.py; a new one shows its raw name).
const LABELS: Record<string, string> = {
  none: "No transition (straight cut)",
  fade: "Fade",
  dissolve: "Dissolve",
  slideleft: "Slide left",
  wipeleft: "Wipe left",
};

// Asks the backend how far the video has got.
function checkJob(onJob: (job: VideoJob) => void, onError: (message: string) => void) {
  getVideoJob()
    .then(onJob)
    .catch((e: Error) => onError(e.message));
}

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
  const running = job?.state === "running";

  // After a page refresh, pick up a video that is still being made. (An older
  // finished or failed one is not shown again: the files may have changed since.)
  useEffect(() => {
    checkJob((j) => {
      if (j.state === "running") setJob(j);
    }, setError);
  }, []);

  // While a video is being made, ask how far it has got once a second.
  useEffect(() => {
    onBusyChange(running);
    if (!running) return;
    const timer = setInterval(() => {
      checkJob((j) => {
        setJob(j);
        setError(null); // the backend answered, so an older error no longer applies
      }, setError);
    }, 1000);
    return () => clearInterval(timer);
  }, [running, onBusyChange]);

  async function make() {
    setError(null);
    try {
      setJob(
        await startVideo({
          clips: clips.map((c) => c.id),
          transitions: Array(clips.length - 1).fill(transition),
          texts: toTextItems(textRows),
        })
      );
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
          disabled={running || clips.length === 0}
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
