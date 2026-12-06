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

async function request(url: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new Error(BACKEND_DOWN); // no answer at all: the app is not running
  }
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

export type UploadedFile = {
  id: string;
  name: string;
  kind: UploadKind;
  seconds: number;
  size: number;
  has_thumbnail: boolean;
};

export type UploadList = {
  files: UploadedFile[];
  clip_seconds: number;
  max_clip_seconds: number;
  // The backend's limits, so the page never keeps its own copy of them.
  accepted_extensions: string[];
  max_upload_bytes: number;
};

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
