"use client";

import { useEffect, useRef, useState, type DragEvent } from "react";
import {
  deleteUpload,
  listUploads,
  reorderUploads,
  thumbnailUrl,
  uploadFile,
  type UploadList,
  type UploadedFile,
} from "@/lib/api";
import { formatDuration, formatSize } from "@/lib/format";
import MakeVideoBar from "./MakeVideoBar";

// The uploads half: a drop area, files being uploaded, and the uploaded list.

type Pending = { key: number; name: string; progress: number; error: string | null };

let nextKey = 0;

// Checks done in the browser so the user hears about obvious problems at once,
// without waiting for a big upload. The limits come from the backend, which
// checks everything again.
function problemWith(file: File, limits: UploadList | null): string | null {
  if (!limits) return null;
  const dot = file.name.lastIndexOf(".");
  const extension = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!limits.accepted_extensions.includes(extension)) {
    const allowed = limits.accepted_extensions.map((e) => e.slice(1).toUpperCase()).join(", ");
    return `This kind of file isn't supported. Please use one of: ${allowed}.`;
  }
  if (file.size > limits.max_upload_bytes) {
    return `This file is too big. The limit is ${formatSize(limits.max_upload_bytes)}.`;
  }
  return null;
}

export default function UploadPanel() {
  const [list, setList] = useState<UploadList | null>(null);
  const [pending, setPending] = useState<Pending[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [videoBusy, setVideoBusy] = useState(false); // a video is being made
  const inputRef = useRef<HTMLInputElement>(null);
  const queue = useRef(Promise.resolve()); // uploads run one at a time, in order
  const latestRequest = useRef(0); // so an older, slower list answer can't win

  // Reloads the list. Returns an error message, or null if it worked.
  async function refresh(): Promise<string | null> {
    const request = ++latestRequest.current;
    try {
      const fresh = await listUploads();
      if (request === latestRequest.current) setList(fresh);
      return null;
    } catch (e) {
      return (e as Error).message;
    }
  }

  useEffect(() => {
    listUploads()
      .then(setList)
      .catch((e: Error) => setListError(e.message));
  }, []);

  // The files that are joined into the video: clips and pictures, in list order.
  const clips = list?.files.filter((f) => f.kind !== "music") ?? [];

  function update(key: number, change: Partial<Pending>) {
    setPending((p) => p.map((item) => (item.key === key ? { ...item, ...change } : item)));
  }

  function addFiles(files: FileList | null) {
    for (const file of Array.from(files ?? [])) {
      const key = nextKey++;
      const problem = problemWith(file, list);
      setPending((p) => [...p, { key, name: file.name, progress: 0, error: problem }]);
      if (problem) continue;
      queue.current = queue.current.then(async () => {
        try {
          await uploadFile(file, (progress) => update(key, { progress }));
          // Show the new list first, then drop the progress row, so the file never blinks out.
          setListError(await refresh());
          setPending((p) => p.filter((item) => item.key !== key));
        } catch (e) {
          update(key, { error: (e as Error).message });
        }
      });
    }
  }

  async function remove(file: UploadedFile) {
    let error: string | null = null;
    try {
      await deleteUpload(file.id);
    } catch (e) {
      error = (e as Error).message;
    }
    const refreshError = await refresh();
    setListError(error ?? refreshError); // shown after the refresh, so it stays visible
  }

  // Swap a clip or picture with the next one above (-1) or below (+1).
  // Music is not joined into the video, so it is skipped over.
  async function move(file: UploadedFile, direction: -1 | 1) {
    if (!list) return;
    const ids = list.files.map((f) => f.id);
    const from = ids.indexOf(file.id);
    let to = from + direction;
    while (to >= 0 && to < ids.length && list.files[to].kind === "music") to += direction;
    if (to < 0 || to >= ids.length) return;
    [ids[from], ids[to]] = [ids[to], ids[from]];
    try {
      setList(await reorderUploads(ids));
      setListError(null);
    } catch (e) {
      setListError((e as Error).message);
    }
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    addFiles(event.dataTransfer.files);
  }

  function handleDragLeave(event: DragEvent) {
    // Moving over the button or text inside the area also counts as "leaving";
    // only react when the pointer really leaves the area.
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
  }

  return (
    <section className="panel uploads" aria-label="Your files">
      <h2>Your files</h2>

      <div
        className={`drop-zone${dragging ? " dragging" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <p>Drag clips, pictures or music here</p>
        <button type="button" className="button" onClick={() => inputRef.current?.click()}>
          Choose files
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={list?.accepted_extensions.join(",")}
          className="visually-hidden"
          aria-label="Choose files to upload"
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = ""; // so the same file can be chosen again
          }}
        />
        {list && (
          <p className="small muted">
            Videos, pictures and music. Up to {formatSize(list.max_upload_bytes)} each.
          </p>
        )}
      </div>

      {list && (
        <p className="small muted total">
          Clips: {formatDuration(list.clip_seconds)} of {formatDuration(list.max_clip_seconds)}
        </p>
      )}
      {listError && (
        <p className="error" role="alert">
          {listError}
        </p>
      )}

      <ul className="file-list">
        {pending.map((item) => (
          <li key={`pending-${item.key}`} className="file-row">
            <span className="thumb icon" aria-hidden="true">⇪</span>
            <span className="file-info">
              <span className="file-name">{item.name}</span>
              {item.error ? (
                <span className="error small" role="alert">
                  {item.error}
                </span>
              ) : (
                <progress value={item.progress} max={1} aria-label={`Uploading ${item.name}`} />
              )}
            </span>
            {item.error && (
              <button
                type="button"
                className="link-button"
                onClick={() => setPending((p) => p.filter((x) => x.key !== item.key))}
              >
                Dismiss
              </button>
            )}
          </li>
        ))}

        {list?.files.map((file) => (
          <li key={file.id} className="file-row">
            {file.kind === "music" ? (
              <span className="order-buttons" />
            ) : (
              <span className="order-buttons">
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move ${file.name} up`}
                  disabled={videoBusy || file.id === clips[0]?.id}
                  onClick={() => move(file, -1)}
                >
                  ▲
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move ${file.name} down`}
                  disabled={videoBusy || file.id === clips[clips.length - 1]?.id}
                  onClick={() => move(file, 1)}
                >
                  ▼
                </button>
              </span>
            )}
            {file.has_thumbnail ? (
              // eslint-disable-next-line @next/next/no-img-element -- static export: plain img
              <img className="thumb" src={thumbnailUrl(file.id)} alt="" />
            ) : (
              <span className="thumb icon" aria-hidden="true">
                {file.kind === "music" ? "♪" : "▶"}
              </span>
            )}
            <span className="file-info">
              <span className="file-name">{file.name}</span>
              <span className="small muted">
                {file.kind === "picture" ? "Picture · " : ""}
                {formatDuration(file.seconds)} · {formatSize(file.size)}
              </span>
            </span>
            <button
              type="button"
              className="link-button"
              aria-label={`Delete ${file.name}`}
              disabled={videoBusy}
              onClick={() => remove(file)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>

      {list && list.files.length === 0 && pending.length === 0 && (
        <p className="muted small">No files yet.</p>
      )}

      {list && (
        <MakeVideoBar clips={clips} transitions={list.transitions} onBusyChange={setVideoBusy} />
      )}
    </section>
  );
}
