"use client";

import { isListening, type CaptionJob, type CaptionLine } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import { STYLE_LABELS } from "./TextItemsEditor";

// Captions from the voice: pick a style, find the words, then read and fix
// them before making the video. (Later the chat will start this itself.)

export type CaptionRow = CaptionLine & { key: number };

let nextKey = 0;

export function toCaptionRows(lines: CaptionLine[]): CaptionRow[] {
  return lines.map((line) => ({ ...line, key: nextKey++ }));
}

/** "en" -> "English" (falls back to the code). */
function languageName(code: string): string {
  try {
    return new Intl.DisplayNames(["en"], { type: "language" }).of(code) ?? code;
  } catch {
    return code;
  }
}

type Props = {
  job: CaptionJob | null;
  rows: CaptionRow[];
  onRowsChange: (rows: CaptionRow[]) => void;
  style: string;
  onStyleChange: (style: string) => void;
  styles: string[];
  stale: boolean; // the clips changed since the words were found
  canFind: boolean;
  onFind: () => void;
  disabled: boolean; // a video is being made
};

export default function CaptionsEditor({
  job, rows, onRowsChange, style, onStyleChange, styles, stale, canFind, onFind, disabled,
}: Props) {
  const busy = isListening(job);

  function change(key: number, text: string) {
    onRowsChange(rows.map((row) => (row.key === key ? { ...row, text } : row)));
  }

  return (
    <fieldset className="text-items" disabled={disabled}>
      <legend>Captions from the voice</legend>
      <div className="row-controls">
        <select
          aria-label="Caption style"
          value={style}
          onChange={(e) => onStyleChange(e.target.value)}
        >
          {styles.map((s) => (
            <option key={s} value={s}>
              {STYLE_LABELS[s] ?? s}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="button"
          onClick={onFind}
          disabled={busy || !canFind}
        >
          {rows.length && !stale ? "Find the words again" : "Find the words"}
        </button>
      </div>

      {busy && job && (
        <div>
          <p className="small">
            {job.state === "preparing"
              ? job.message ?? "Getting your video's sound ready…"
              : `Listening to your video… ${Math.round(job.progress * 100)}%`}
          </p>
          {job.state === "listening" && (
            <progress value={job.progress} max={1} aria-label="Listening to your video" />
          )}
        </div>
      )}

      {!busy && (job?.state === "no_speech" || job?.state === "failed") && (
        <p className={job.state === "failed" ? "error small" : "small"} role="alert">
          {job.message}
        </p>
      )}

      {stale && (
        <p className="small" role="alert">
          Your clips changed — please find the words again.
        </p>
      )}

      {!busy && !stale && rows.length > 0 && (
        <>
          <p className="small muted">
            {job?.language ? `Heard: ${languageName(job.language)}. ` : ""}
            Fix any wrong word below. Empty a line to leave it out.
          </p>
          <ol className="caption-list">
            {rows.map((row, i) => (
              <li key={row.key} className="caption-row">
                <span className="small muted caption-time">
                  {formatDuration(row.start)}–{formatDuration(row.end)}
                </span>
                <input
                  type="text"
                  aria-label={`Caption ${i + 1}`}
                  value={row.text}
                  onChange={(e) => change(row.key, e.target.value)}
                />
                <button
                  type="button"
                  className="link-button"
                  aria-label={`Remove caption ${i + 1}`}
                  onClick={() => onRowsChange(rows.filter((r) => r.key !== row.key))}
                >
                  Remove
                </button>
              </li>
            ))}
          </ol>
        </>
      )}

      {!busy && !rows.length && !stale && job?.state !== "no_speech" && (
        <p className="small muted">
          The app listens to the voices in your clips on this computer and writes the words for
          you. The first time, it downloads a speech model once, which can take a few minutes.
        </p>
      )}
    </fieldset>
  );
}
