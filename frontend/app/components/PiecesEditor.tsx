"use client";

import { useState } from "react";
import { pieceSeconds, type Piece, type UploadedFile } from "@/lib/api";
import { formatDuration } from "@/lib/format";

// The pieces of clips the video is made of, in order: which clip, from when to
// when inside it, and how fast. The user (or the chat) can trim, remove a
// middle part (two pieces of one clip), reuse a clip, speed up or slow down.
// Without any cut, there is one whole piece per clip, in the file list order.
// Each piece also fits the tall screen (black bars) or fills it (zoomed in),
// keeping the left, centre or right in view.

export type PieceRow = {
  key: string;
  clip: string;
  from: string;
  to: string;
  speed: number;
  fit: string;
  keep: string;
};

const FIT = "fit";
const CENTRE = "centre";

let nextKey = 0;

// A time a hair past the end of a clip (from rounding) counts as the end, as
// in the backend (END_SLACK in backend/app/pieces.py), so captions found for
// these pieces are known to still fit.
const END_SLACK = 0.05;

/** Rows for the given pieces (e.g. from the chat). */
export function pieceRowsFrom(pieces: Piece[]): PieceRow[] {
  return pieces.map((p) => ({
    key: `piece-${nextKey++}`,
    clip: p.clip,
    from: String(Number(p.start.toFixed(2))),
    to: String(Number(p.end.toFixed(2))),
    speed: p.speed,
    fit: p.fit ?? FIT,
    keep: p.keep ?? CENTRE,
  }));
}

/** One whole piece per clip. Keys follow the clip, so rows stay put between renders. */
export function wholeRows(clips: UploadedFile[]): PieceRow[] {
  return clips.map((c) => ({
    key: `whole-${c.id}`,
    clip: c.id,
    from: "0",
    to: String(c.seconds),
    speed: 1,
    fit: FIT,
    keep: CENTRE,
  }));
}

/** A whole piece of one clip, as a new row. */
export function newPieceRow(clip: UploadedFile): PieceRow {
  return {
    key: `piece-${nextKey++}`,
    clip: clip.id,
    from: "0",
    to: String(clip.seconds),
    speed: 1,
    fit: FIT,
    keep: CENTRE,
  };
}

/** What the backend needs. Empty "from" means 0, empty "to" means the clip's
 * end. Throws an Error with a message for the user if a time isn't a number. */
export function toPieces(rows: PieceRow[], clips: UploadedFile[]): Piece[] {
  return rows.map((row, i) => {
    const clip = clips.find((c) => c.id === row.clip);
    const length = clip?.seconds ?? 0;
    const start = row.from.trim() === "" ? 0 : Number(row.from);
    let end = row.to.trim() === "" ? length : Number(row.to);
    if (!Number.isFinite(start) || !Number.isFinite(end)) {
      throw new Error(`Piece ${i + 1}: times must be seconds, like 2 or 3.5.`);
    }
    if (clip && end > length && end <= length + END_SLACK) end = length;
    return {
      clip: row.clip,
      start,
      end,
      speed: clip?.kind === "picture" ? 1 : row.speed,
      fit: row.fit,
      keep: row.keep,
    };
  });
}

/** The rows that make sense as pieces (a row with a half-typed time is left out). */
export function usablePieces(rows: PieceRow[], clips: UploadedFile[]): Piece[] {
  return rows.flatMap((row) => {
    try {
      const [piece] = toPieces([row], clips);
      return piece.end > piece.start && piece.speed > 0 ? [piece] : [];
    } catch {
      return [];
    }
  });
}

const FIT_LABELS: Record<string, string> = {
  fit: "Fit (black bars)",
  fill: "Fill (zoom in)",
};
const KEEP_LABELS: Record<string, string> = {
  left: "Keep left",
  centre: "Keep centre",
  right: "Keep right",
};

function speedLabel(speed: number): string {
  if (speed === 1) return "1x (normal)";
  return speed < 1 ? `${speed}x (slow)` : `${speed}x (fast)`;
}

type Props = {
  rows: PieceRow[]; // the pieces shown (whole clips when not cut)
  cut: boolean; // the user or the chat changed the pieces
  clips: UploadedFile[]; // clips and pictures that can be used
  onChange: (rows: PieceRow[]) => void;
  onWholeClips: () => void;
  speeds: number[];
  fits: string[];
  keeps: string[];
  maxPieces: number;
  disabled: boolean;
};

export default function PiecesEditor({
  rows, cut, clips, onChange, onWholeClips, speeds, fits, keeps, maxPieces, disabled,
}: Props) {
  const [toAdd, setToAdd] = useState("");
  const adding = clips.find((c) => c.id === toAdd) ?? clips[0];

  function change(key: string, update: Partial<PieceRow>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...update } : row)));
  }

  function move(at: number, direction: -1 | 1) {
    const next = [...rows];
    [next[at], next[at + direction]] = [next[at + direction], next[at]];
    onChange(next);
  }

  if (clips.length === 0) {
    return <p className="hint">Upload a clip or picture, then you can cut it here.</p>;
  }

  return (
    <fieldset className="settings-fieldset" disabled={disabled}>
      <legend className="visually-hidden">Pieces of clips</legend>
      <ol className="piece-list">
        {rows.map((row, i) => {
          const clip = clips.find((c) => c.id === row.clip);
          const n = i + 1;
          const [usable] = usablePieces([row], clips);
          const picture = clip?.kind === "picture";
          const offered = speeds.includes(row.speed) ? speeds : [...speeds, row.speed].sort((a, b) => a - b);
          return (
            <li key={row.key} className="piece-row">
              <span className="piece-name" title={clip?.name}>
                {n}. {clip?.name ?? "(deleted clip)"}
              </span>
              <div className="row-controls">
                <label className="time-input">
                  from
                  <input
                    type="number"
                    min={0}
                    step={0.1}
                    placeholder="0"
                    aria-label={`Piece ${n} starts at (seconds in the clip)`}
                    value={row.from}
                    onChange={(e) => change(row.key, { from: e.target.value })}
                  />
                </label>
                <label className="time-input">
                  to
                  <input
                    type="number"
                    min={0}
                    step={0.1}
                    placeholder="end"
                    aria-label={`Piece ${n} ends at (seconds in the clip)`}
                    value={row.to}
                    onChange={(e) => change(row.key, { to: e.target.value })}
                  />
                </label>
                <select
                  aria-label={`Speed of piece ${n}`}
                  value={picture ? 1 : row.speed}
                  disabled={picture}
                  title={picture ? "Pictures always show at normal speed" : undefined}
                  onChange={(e) => change(row.key, { speed: Number(e.target.value) })}
                >
                  {offered.map((s) => (
                    <option key={s} value={s}>
                      {speedLabel(s)}
                    </option>
                  ))}
                </select>
                <span className="piece-length muted" aria-label={`Piece ${n} lasts`}>
                  {usable ? formatDuration(pieceSeconds(usable)) : "–"}
                </span>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move piece ${n} up`}
                  title="Move up"
                  disabled={i === 0}
                  onClick={() => move(i, -1)}
                >
                  ▲
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move piece ${n} down`}
                  title="Move down"
                  disabled={i === rows.length - 1}
                  onClick={() => move(i, 1)}
                >
                  ▼
                </button>
                <button
                  type="button"
                  className="icon-button delete"
                  aria-label={`Remove piece ${n}`}
                  title="Remove"
                  disabled={rows.length === 1}
                  onClick={() => onChange(rows.filter((r) => r.key !== row.key))}
                >
                  ✕
                </button>
              </div>
              <div className="row-controls piece-looks">
                <select
                  aria-label={`How piece ${n} fills the screen`}
                  value={row.fit}
                  onChange={(e) => change(row.key, { fit: e.target.value })}
                >
                  {fits.map((f) => (
                    <option key={f} value={f}>
                      {FIT_LABELS[f] ?? f}
                    </option>
                  ))}
                </select>
                {row.fit === "fill" && (
                  <select
                    aria-label={`Part of piece ${n} kept in view`}
                    value={row.keep}
                    onChange={(e) => change(row.key, { keep: e.target.value })}
                  >
                    {keeps.map((k) => (
                      <option key={k} value={k}>
                        {KEEP_LABELS[k] ?? k}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      <div className="row-controls add-piece">
        <select
          aria-label="Clip for a new piece"
          value={adding?.id ?? ""}
          onChange={(e) => setToAdd(e.target.value)}
        >
          {clips.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="link-button"
          disabled={!adding || rows.length >= maxPieces}
          onClick={() => adding && onChange([...rows, newPieceRow(adding)])}
        >
          + Add piece
        </button>
        {cut && (
          <button type="button" className="link-button" onClick={onWholeClips}>
            Use whole clips
          </button>
        )}
      </div>
      <p className="hint">
        Times are seconds inside each clip. The video plays these pieces in this order.
        &quot;Fill&quot; zooms a wide clip in so there are no black bars, cutting off its sides.
        Ask the chat to cut for you, like &quot;cut the first 3 seconds&quot;, &quot;make it 30
        seconds&quot; or &quot;fill the screen and keep me in view&quot;.
      </p>
    </fieldset>
  );
}
