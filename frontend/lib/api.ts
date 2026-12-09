// Talks to the backend. All addresses are relative, so the same code works
// when the page is served by FastAPI (Docker or local) and in `npm run dev`.
// Every function either returns data or throws an Error whose message is
// safe to show the user.

export type Status = {
  ffmpeg_found: boolean;
  ffmpeg_message: string | null;
  has_key: boolean;
  key_hint: string | null;
};

export const BACKEND_DOWN =
  "The app's backend is not answering. Please make sure the app is running, then refresh this page.";

const GENERIC_ERROR = "Something went wrong. Please try again.";

// The app's version this page was loaded with (sent by the backend with every
// answer). If the app is updated and restarted while the page is open, later
// answers carry a new one: the old page can't use the new app properly, so it
// asks the user to reload (see onAppUpdated).
let pageVersion: string | null = null;
const updateListeners = new Set<() => void>();

/** Call `listener` when the app was updated while this page was open. Returns
 * a function that stops listening. */
export function onAppUpdated(listener: () => void): () => void {
  updateListeners.add(listener);
  return () => {
    updateListeners.delete(listener);
  };
}

/** For tests: forget the version this page was loaded with. */
export function forgetAppVersion(): void {
  pageVersion = null;
}

function noticeVersion(response: Response) {
  const version = response.headers?.get?.("X-App-Version");
  if (!version) return;
  if (pageVersion === null) pageVersion = version;
  else if (version !== pageVersion) updateListeners.forEach((listener) => listener());
}

async function request(url: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new Error(BACKEND_DOWN); // no answer at all: the app is not running
  }
  noticeVersion(response);
  if (!response.ok) throw new Error(await errorMessage(response));
  return response;
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
  } catch {
    // Not JSON: fall through to the generic message.
  }
  return GENERIC_ERROR;
}

export async function getStatus(): Promise<Status> {
  return (await request("/api/status")).json();
}

export async function saveKey(key: string): Promise<Status> {
  const response = await request("/api/key", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ key }),
  });
  return response.json();
}

export async function deleteKey(): Promise<void> {
  await request("/api/key", { method: "DELETE" });
}

// --- Uploads ---

export type UploadKind = "video" | "picture" | "music";

// Whether the chat knows what happens in a clip or picture: waiting in line,
// being looked at now, done, or failed. Music is never looked at (null).
export type SummaryState = "waiting" | "watching" | "done" | "failed";

export type UploadedFile = {
  id: string;
  name: string;
  kind: UploadKind;
  seconds: number;
  size: number;
  has_thumbnail: boolean;
  summary_state?: SummaryState | null;
  summary?: string | null; // one sentence about the clip, once done
  summary_message?: string | null; // why looking at it failed
};

export type UploadList = {
  files: UploadedFile[];
  clip_seconds: number;
  max_clip_seconds: number;
  // The backend's limits, so the page never keeps its own copy of them.
  accepted_extensions: string[];
  max_upload_bytes: number;
  transitions: string[]; // the transition styles that can be used between clips
  transition_seconds: number; // how long two clips overlap during a transition
  text_styles: string[]; // the ready text styles
  max_text_chars: number;
  max_text_items: number;
  music_levels: string[]; // how loud background music can be
  default_music_level: string;
  speeds?: number[]; // the speeds offered for a piece of a clip
  max_pieces?: number;
  max_video_seconds?: number; // the finished video's longest length
  fits?: string[]; // how a piece fills the screen: "fit" (black bars) or "fill" (zoomed in)
  keeps?: string[]; // which part stays in view when filling: left, centre, right
  qualities?: string[]; // file sizes: best, smaller, smallest
  default_quality?: string;
  watch_message?: string | null; // e.g. the speech model is downloading the first time
};

// Used when an older backend doesn't send them.
export const DEFAULT_SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4];
export const DEFAULT_MAX_PIECES = 30;
export const DEFAULT_FITS = ["fit", "fill"];
export const DEFAULT_KEEPS = ["left", "centre", "right"];
export const DEFAULT_QUALITIES = ["best", "smaller", "smallest"];

export function isBeingLookedAt(file: UploadedFile): boolean {
  return file.summary_state === "waiting" || file.summary_state === "watching";
}

// Look at a clip or picture again (after it failed). Returns the new list.
export async function lookAgain(id: string): Promise<UploadList> {
  return (await request(`/api/uploads/${id}/summary`, { method: "POST" })).json();
}

export async function reorderUploads(ids: string[]): Promise<UploadList> {
  const response = await request("/api/uploads/order", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
  return response.json();
}

// --- Making the video ---

export type VideoJob = {
  state: "idle" | "running" | "done" | "failed";
  progress: number; // 0 to 1
  video: string | null; // file name of the finished video
  message: string | null; // why it failed
};

// Words shown on the video: style, and when (seconds of the finished video).
// No end (null) means "until the end of the video".
export type TextItem = { text: string; style: string; start: number; end: number | null };

// A caption from the voice: its words and when it shows.
export type CaptionLine = { text: string; start: number; end: number };

// A piece of a clip or picture: from when to when inside it (seconds of the
// clip itself), and how fast (0.5 = slow motion, 2 = twice as fast). It fits
// the tall screen with black bars ("fit", the default) or fills it, zoomed in
// ("fill"), keeping the left, centre or right in view.
export type Piece = {
  clip: string;
  start: number;
  end: number;
  speed: number;
  fit?: string;
  keep?: string;
};

/** How long a piece lasts in the finished video. */
export function pieceSeconds(piece: Piece): number {
  return (piece.end - piece.start) / piece.speed;
}

/** One piece per clip or picture: each whole, at normal speed. */
export function wholePieces(clips: UploadedFile[]): Piece[] {
  return clips.map((c) => ({ clip: c.id, start: 0, end: c.seconds, speed: 1 }));
}

// The pieces of clips in order, and one transition for each join between two.
export type ClipPlan = { pieces: Piece[]; transitions: string[] };

// Background music: an uploaded music file and how loud it is.
export type MusicChoice = { id: string; volume: string };

// What to make: the clips, any text on top, any captions (found, then
// corrected by the user) in one style, and any background music.
export type EditPlan = ClipPlan & {
  texts: TextItem[];
  captions?: { style: string; lines: CaptionLine[] };
  music?: MusicChoice;
  quality?: string; // file size: best, smaller or smallest
};

export type CaptionJob = {
  state: "idle" | "preparing" | "listening" | "done" | "no_speech" | "failed";
  progress: number; // 0 to 1, while listening
  message: string | null; // download note, no speech, or failure
  language: string | null; // language code heard, e.g. "en"
  captions: CaptionLine[];
  // The pieces of clips and transitions the captions were found for.
  clips: string[];
  pieces?: Piece[];
  transitions: string[];
};

export function isListening(job: CaptionJob | null): boolean {
  return job?.state === "preparing" || job?.state === "listening";
}

/** A short label for "these pieces joined with these transitions", to tell
 * whether captions still match the clips. Fit and fill don't change the sound,
 * so they are left out. */
export function clipsKey(plan: { pieces?: Piece[]; transitions: string[] }): string {
  const n = (x: number) => Number(x.toFixed(3));
  const pieces = (plan.pieces ?? []).map((p) => `${p.clip}@${n(p.start)}-${n(p.end)}x${n(p.speed)}`);
  return `${pieces.join(",")}|${plan.transitions.join(",")}`;
}

export async function getCaptionJob(): Promise<CaptionJob> {
  return (await request("/api/captions")).json();
}

export async function findCaptions(plan: ClipPlan): Promise<CaptionJob> {
  const response = await request("/api/captions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(plan),
  });
  return response.json();
}

// The user's date and time, like "20261206-153012", used to name the video.
export function localTimeStamp(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return (
    `${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}-` +
    `${two(now.getHours())}${two(now.getMinutes())}${two(now.getSeconds())}`
  );
}

export async function getVideoJob(): Promise<VideoJob> {
  return (await request("/api/video")).json();
}

export async function startVideo(plan: EditPlan): Promise<VideoJob> {
  const response = await request("/api/video", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...plan, local_time: localTimeStamp() }),
  });
  return response.json();
}

// --- The chat ---

export type ChatTurn = { role: "user" | "assistant"; content: string };

// What the settings are now, so the chat changes only what the user asks.
export type ChatSettings = {
  transition: string;
  pieces: Piece[] | null; // null: whole clips, in the list order
  texts: TextItem[];
  music: MusicChoice | null;
  caption_style: string;
  quality: string; // file size: best, smaller or smallest
  captions_ready: boolean; // captions were found and still fit the clips
};

// Settings the chat wants changed; null means "keep it as it is".
// The backend has already checked them.
export type ChatEdit = {
  clip_order: string[] | null; // every clip and picture, in the new order
  pieces?: Piece[] | null; // the pieces to use, in order; [] means whole clips again
  transition: string | null;
  texts: TextItem[] | null; // the full new list; [] removes all text
  music: MusicChoice | null;
  remove_music: boolean;
  caption_style: string | null;
  quality?: string | null; // file size
};

export type ChatAction = "none" | "make_video" | "find_captions";

export type ChatReply = {
  reply: string;
  edit: ChatEdit | null;
  action: ChatAction;
  note: string | null; // why something could not be done, in plain words
};

// What the chat asks the right half to do, once: apply the settings, then
// the action. The id tells one order from the next.
export type ChatOrder = { id: number; edit: ChatEdit | null; action: ChatAction };

export async function sendChat(messages: ChatTurn[], current: ChatSettings): Promise<ChatReply> {
  const response = await request("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages, current }),
  });
  return response.json();
}

export function videoUrl(name: string): string {
  return `/api/videos/${name}`;
}

// The same video, sent as a download, so the browser saves it under its name.
export function videoDownloadUrl(name: string): string {
  return `${videoUrl(name)}?download=1`;
}

export async function listUploads(): Promise<UploadList> {
  return (await request("/api/uploads")).json();
}

export async function deleteUpload(id: string): Promise<void> {
  await request(`/api/uploads/${id}`, { method: "DELETE" });
}

export function thumbnailUrl(id: string): string {
  return `/api/uploads/${id}/thumbnail`;
}

// Uses XMLHttpRequest instead of fetch, because only it reports upload progress.
export function uploadFile(file: File, onProgress: (fraction: number) => void): Promise<UploadedFile> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/uploads");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => reject(new Error(BACKEND_DOWN));
    xhr.onload = () => {
      let body: { detail?: unknown } | null = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        // Not JSON: handled below.
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) {
        resolve(body as UploadedFile);
      } else {
        reject(new Error(typeof body?.detail === "string" ? body.detail : GENERIC_ERROR));
      }
    };
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}
