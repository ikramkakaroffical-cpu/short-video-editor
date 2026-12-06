"use client";

import type { TextItem } from "@/lib/api";

// Rows of text to show on the video: words, ready style, and from/to seconds.
// (Later the chat will fill in the same text items.)

export type TextRow = { key: number; text: string; style: string; from: string; to: string };

// Friendly names for the backend's text styles (keep in step with
// TEXT_STYLES in backend/app/text.py; a new one shows its raw name).
export const STYLE_LABELS: Record<string, string> = {
  bold: "Bold (big, centre)",
  clean: "Clean (dark bar, bottom)",
  highlight: "Highlight (yellow box, top)",
};

let nextKey = 0;

export function newTextRow(style: string): TextRow {
  return { key: nextKey++, text: "", style, from: "", to: "" };
}

/** Seconds typed in a box: empty gives `empty`; anything impossible (like
 * 1e999) is an error with a message for the user. */
function seconds(typed: string, empty: number | null): number | null {
  if (typed.trim() === "") return empty;
  const value = Number(typed);
  if (!Number.isFinite(value)) throw new Error("Text times must be seconds, like 2 or 3.5.");
  return value;
}

/** What the backend needs: empty "from" means 0, empty "to" means "until the end". */
export function toTextItems(rows: TextRow[]): TextItem[] {
  return rows.map((row) => ({
    text: row.text,
    style: row.style,
    start: seconds(row.from, 0) as number,
    end: seconds(row.to, null),
  }));
}

type Props = {
  rows: TextRow[];
  onChange: (rows: TextRow[]) => void;
  styles: string[];
  maxChars: number;
  maxItems: number;
  disabled: boolean;
};

export default function TextItemsEditor({ rows, onChange, styles, maxChars, maxItems, disabled }: Props) {
  function change(key: number, update: Partial<TextRow>) {
    onChange(rows.map((row) => (row.key === key ? { ...row, ...update } : row)));
  }

  return (
    <fieldset className="text-items" disabled={disabled}>
      <legend>Text on video</legend>
      {rows.map((row, i) => (
        <div key={row.key} className="text-row">
          <input
            type="text"
            aria-label={`Text ${i + 1}`}
            placeholder="Your words"
            maxLength={maxChars}
            value={row.text}
            onChange={(e) => change(row.key, { text: e.target.value })}
          />
          <div className="text-row-controls">
            <select
              aria-label={`Style of text ${i + 1}`}
              value={row.style}
              onChange={(e) => change(row.key, { style: e.target.value })}
            >
              {styles.map((s) => (
                <option key={s} value={s}>
                  {STYLE_LABELS[s] ?? s}
                </option>
              ))}
            </select>
            <label className="time-input">
              from
              <input
                type="number"
                min={0}
                step={0.1}
                placeholder="0"
                aria-label={`Text ${i + 1} starts at (seconds)`}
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
                aria-label={`Text ${i + 1} ends at (seconds)`}
                value={row.to}
                onChange={(e) => change(row.key, { to: e.target.value })}
              />
            </label>
            <button
              type="button"
              className="link-button"
              aria-label={`Remove text ${i + 1}`}
              onClick={() => onChange(rows.filter((r) => r.key !== row.key))}
            >
              Remove
            </button>
          </div>
        </div>
      ))}
      <button
        type="button"
        className="link-button add-text"
        onClick={() => onChange([...rows, newTextRow(styles[0] ?? "bold")])}
        disabled={rows.length >= maxItems}
      >
        + Add text
      </button>
      <p className="small muted">
        Times are in seconds of the finished video. Leave &quot;to&quot; empty to show it until
        the end. Emojis can&apos;t be shown.
      </p>
    </fieldset>
  );
}
