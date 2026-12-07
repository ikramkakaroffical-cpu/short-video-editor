// Small helpers to show lengths and sizes in a friendly way.

/** 12.4 -> "0:12", 75 -> "1:15" */
export function formatDuration(seconds: number): string {
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** How long the finished video will be: all clips, minus the overlap of each
 * transition (never more than half of either clip). Same rule as the backend
 * (`overlap` in backend/app/render.py). */
export function videoSeconds(clipSeconds: number[], transition: string, overlapSeconds: number): number {
  let total = clipSeconds.reduce((sum, s) => sum + s, 0);
  if (transition !== "none") {
    for (let i = 1; i < clipSeconds.length; i++) {
      total -= Math.min(overlapSeconds, clipSeconds[i - 1] / 2, clipSeconds[i] / 2);
    }
  }
  return total;
}

/** 900 -> "900 B", 2_400_000 -> "2.3 MB", 500 MB exactly -> "500 MB" */
export function formatSize(bytes: number): string {
  // Number(...) drops a trailing ".0", so 500.0 shows as 500.
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${Math.round(bytes / 1024)} KB`;
  if (bytes < 1024 ** 3) return `${Number((bytes / 1024 ** 2).toFixed(1))} MB`;
  return `${Number((bytes / 1024 ** 3).toFixed(2))} GB`;
}
