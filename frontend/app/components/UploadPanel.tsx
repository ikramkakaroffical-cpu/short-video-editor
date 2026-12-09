"use client";

import { useCallback, useEffect, useRef, useState, type DragEvent, type ReactNode } from "react";
import {
  deleteUpload,
  isBeingLookedAt,
  listUploads,
  lookAgain,
  reorderUploads,
  thumbnailUrl,
  uploadFile,
  type ChatOrder,
  type ChatSettings,
  type Piece,
  type UploadList,
  type UploadedFile,
} from "@/lib/api";
import { formatDuration, formatSize } from "@/lib/format";
import { usePolling } from "@/lib/usePolling";
import MakeVideoBar from "./MakeVideoBar";
import Timeline from "./Timeline";

// The right half: your files (with a timeline of their lengths), then the
// video settings and the Make video bar. Files can be dropped anywhere in this half.
// An order from the chat puts the clips in its order first, then goes on to
// the settings (MakeVideoBar), so the video is made in the new order.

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

// How each kind of file is named, and its icon when it has no preview picture.
const KINDS = {
  video: { name: "Video", icon: "▶" },
  picture: { name: "Picture", icon: "▶" },
  music: { name: "Music", icon: "♪" },
};

/** "Video, 0:15, 24 MB": what a file is, how long, and how big. */
function describe(file: UploadedFile): string {
  return `${KINDS[file.kind].name}, ${formatDuration(file.seconds)}, ${formatSize(file.size)}`;
}

/** Whether the chat knows what happens in a clip or picture (not for music).
 * It is a status area, so screen readers say when it changes. */
function SummaryLine(props: {
  file: UploadedFile;
  watchMessage: string | null;
  onLookAgain: (file: UploadedFile) => void;
}) {
  return (
    <span className="file-look-status" role="status">
      <SummaryText {...props} />
    </span>
  );
}

function SummaryText(props: {
  file: UploadedFile;
  watchMessage: string | null;
  onLookAgain: (file: UploadedFile) => void;
}) {
  const { file } = props;
  switch (file.summary_state) {
    case "waiting":
      return <span className="file-look">Waiting for the chat to look at it…</span>;
    case "watching":
      return (
        <span className="file-look">
          The chat is looking at it…{props.watchMessage ? ` ${props.watchMessage}` : ""}
        </span>
      );
    case "done":
      return (
        <span className="file-look" title={file.summary ?? undefined}>
          Seen: {file.summary}
        </span>
      );
    case "failed":
      return (
        <span className="file-look failed">
          <span className="error">{file.summary_message}</span>{" "}
          <button
            type="button"
            className="link-button"
            aria-label={`Try again with ${file.name}`}
            onClick={() => props.onLookAgain(file)}
          >
            Try again
          </button>
        </span>
      );
    default:
      return null;
  }
}

/** One uploaded file: its preview, name and details, then its buttons. */
function FileRow({
  file,
  summary,
  children,
}: {
  file: UploadedFile;
  summary?: ReactNode;
  children: ReactNode;
}) {
  return (
    <li className="file-row">
      {file.has_thumbnail ? (
        // draggable={false}: dropping a preview back on the list must not upload it.
        // eslint-disable-next-line @next/next/no-img-element -- static export: plain img
        <img className="thumb" src={thumbnailUrl(file.id)} alt="" draggable={false} />
      ) : (
        <span className="thumb icon" aria-hidden="true">
          {KINDS[file.kind].icon}
        </span>
      )}
      <span className="file-info">
        <span className="file-name">{file.name}</span>
        <span className="file-meta">{describe(file)}</span>
        {summary}
      </span>
      <span className="row-actions">{children}</span>
    </li>
  );
}

function DeleteButton(props: {
  file: UploadedFile;
  disabled: boolean;
  onDelete: (file: UploadedFile) => void;
}) {
  return (
    <button
      type="button"
      className="icon-button delete"
      aria-label={`Delete ${props.file.name}`}
      title="Delete"
      disabled={props.disabled}
      onClick={() => props.onDelete(props.file)}
    >
      ✕
    </button>
  );
}

type Props = {
  order?: ChatOrder | null; // the chat's latest order
  onSettingsChange?: (settings: ChatSettings) => void;
};

export default function UploadPanel({ order = null, onSettingsChange }: Props) {
  const [list, setList] = useState<UploadList | null>(null);
  const [pending, setPending] = useState<Pending[]>([]);
  const [listError, setListError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [videoBusy, setVideoBusy] = useState(false); // a video is being made
  const inputRef = useRef<HTMLInputElement>(null);
  const queue = useRef(Promise.resolve()); // uploads run one at a time, in order
  const latestRequest = useRef(0); // so an older, slower list answer can't win
  const [barOrder, setBarOrder] = useState<ChatOrder | null>(null); // passed on after reordering
  const followedOrder = useRef(0); // each order is followed once
  // The pieces the video uses (from the settings below), and whether they were cut.
  const [pieces, setPieces] = useState<{ pieces: Piece[]; cut: boolean; seconds: number } | null>(
    null
  );
  const onPiecesChange = useCallback(
    (used: Piece[], cut: boolean, seconds: number) => setPieces({ pieces: used, cut, seconds }),
    []
  );
  const cut = pieces?.cut ?? false;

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

  // While the chat is looking at clips, ask once a second how it is going.
  // An answer older than a later change (upload, delete, reorder) is ignored.
  const watching = list?.files.some(isBeingLookedAt) ?? false;
  const polling = useRef(false); // a slow answer is waited for, not asked again
  const askList = useCallback(async () => {
    if (polling.current) return null;
    polling.current = true;
    try {
      const request = ++latestRequest.current;
      return { request, fresh: await listUploads() };
    } finally {
      polling.current = false;
    }
  }, []);
  const onListAnswer = useCallback((answer: { request: number; fresh: UploadList } | null) => {
    if (answer && answer.request === latestRequest.current) setList(answer.fresh);
  }, []);
  usePolling(watching, askList, onListAnswer, setListError);

  // An order from the chat: put the clips in its order (every clip once, music
  // last), then pass it on. If reordering fails, stop: the error is shown and
  // no video is made in the wrong order.
  useEffect(() => {
    if (!order || !list || order.id === followedOrder.current) return;
    followedOrder.current = order.id;
    const clipIds = list.files.filter((f) => f.kind !== "music").map((f) => f.id);
    const songIds = list.files.filter((f) => f.kind === "music").map((f) => f.id);
    const wanted = (order.edit?.clip_order ?? []).filter((id) => clipIds.includes(id));
    const ordered = [...wanted, ...clipIds.filter((id) => !wanted.includes(id))];
    const follow = async () => {
      if (ordered.join() !== clipIds.join()) {
        try {
          latestRequest.current++; // an older list answer must not undo this
          setList(await reorderUploads([...ordered, ...songIds]));
          setListError(null);
        } catch (e) {
          setListError((e as Error).message);
          return;
        }
      }
      setBarOrder(order);
    };
    follow();
  }, [order, list]);

  // A file dropped anywhere else on the page (e.g. on the chat) would make the
  // browser open it and leave the app. Ignore such drops instead.
  useEffect(() => {
    const ignoreFileDrop = (event: globalThis.DragEvent) => {
      if (event.dataTransfer?.types.includes("Files")) event.preventDefault();
    };
    window.addEventListener("dragover", ignoreFileDrop);
    window.addEventListener("drop", ignoreFileDrop);
    return () => {
      window.removeEventListener("dragover", ignoreFileDrop);
      window.removeEventListener("drop", ignoreFileDrop);
    };
  }, []);

  // The files that are joined into the video: clips and pictures, in list order.
  // Music is not joined, so it is listed on its own, after them.
  const clips = list?.files.filter((f) => f.kind !== "music") ?? [];
  const songs = list?.files.filter((f) => f.kind === "music") ?? [];
  const empty = list !== null && list.files.length === 0 && pending.length === 0;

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
      latestRequest.current++; // an older list answer must not undo this
      setList(await reorderUploads(ids));
      setListError(null);
    } catch (e) {
      setListError((e as Error).message);
    }
  }

  // Look at a clip again after it failed.
  async function retryLook(file: UploadedFile) {
    try {
      latestRequest.current++;
      setList(await lookAgain(file.id));
      setListError(null);
    } catch (e) {
      setListError((e as Error).message);
    }
  }

  // Only real files (e.g. from the desktop) are uploaded. Things dragged on the
  // page itself carry no files: previews can't be dragged (draggable={false}),
  // and text or links are not files.
  function isFileFromOutside(event: DragEvent): boolean {
    return Array.from(event.dataTransfer.types).includes("Files");
  }

  function handleDragOver(event: DragEvent) {
    if (!isFileFromOutside(event)) return; // not allowed to drop here
    event.preventDefault();
    setDragging(true);
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    if (!isFileFromOutside(event)) return;
    addFiles(event.dataTransfer.files);
  }

  function handleDragLeave(event: DragEvent) {
    // Moving over a row or button inside the area also counts as "leaving";
    // only react when the pointer really leaves the area.
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false);
  }

  const chooseFiles = () => inputRef.current?.click();

  return (
    <section
      className={`panel uploads${dragging ? " dragging" : ""}`}
      aria-label="Your files"
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <header className="panel-header">
        <h2>Your files</h2>
        {!empty && (
          <button type="button" className="button secondary" onClick={chooseFiles}>
            + Add files
          </button>
        )}
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={list?.accepted_extensions.join(",")}
          className="visually-hidden"
          tabIndex={-1} // the visible "Add files" / "Choose files" buttons open it
          aria-label="Choose files to upload"
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = ""; // so the same file can be chosen again
          }}
        />
      </header>

      {list && !empty && (
        <Timeline
          clips={clips}
          pieces={pieces?.pieces}
          cutSeconds={cut ? pieces?.seconds : undefined}
          usedSeconds={list.clip_seconds}
          maxSeconds={list.max_clip_seconds}
        />
      )}

      {listError && (
        <p className="error notice" role="alert">
          {listError}
        </p>
      )}

      <div className="files">
        {empty ? (
          <div className="empty-files">
            <p className="empty-title">No files yet.</p>
            <p className="muted">Drag clips, pictures or music here, or</p>
            <button type="button" className="button" onClick={chooseFiles}>
              Choose files
            </button>
            {list && (
              <p className="small muted">
                Videos, pictures and music. Up to {formatSize(list.max_upload_bytes)} each.
              </p>
            )}
          </div>
        ) : (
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

            {clips.map((file) => (
              <FileRow
                key={file.id}
                file={file}
                summary={
                  <SummaryLine
                    file={file}
                    watchMessage={list?.watch_message ?? null}
                    onLookAgain={retryLook}
                  />
                }
              >
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move ${file.name} up`}
                  title={cut ? "Your video is cut: change the order in the Pieces tab" : "Move up"}
                  disabled={videoBusy || cut || file.id === clips[0]?.id}
                  onClick={() => move(file, -1)}
                >
                  ▲
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Move ${file.name} down`}
                  title={cut ? "Your video is cut: change the order in the Pieces tab" : "Move down"}
                  disabled={videoBusy || cut || file.id === clips[clips.length - 1]?.id}
                  onClick={() => move(file, 1)}
                >
                  ▼
                </button>
                <DeleteButton file={file} disabled={videoBusy} onDelete={remove} />
              </FileRow>
            ))}
          </ul>
        )}

        {!empty && songs.length > 0 && (
          <>
            <h3 className="list-label">Music</h3>
            <ul className="file-list">
              {songs.map((file) => (
                <FileRow key={file.id} file={file}>
                  <DeleteButton file={file} disabled={videoBusy} onDelete={remove} />
                </FileRow>
              ))}
            </ul>
          </>
        )}
      </div>

      {list && (
        <MakeVideoBar
          clips={clips}
          settings={list}
          onBusyChange={setVideoBusy}
          order={barOrder}
          onSettingsChange={onSettingsChange}
          onPiecesChange={onPiecesChange}
        />
      )}
    </section>
  );
}
