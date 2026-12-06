import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ChatPanel from "@/app/components/ChatPanel";
import UploadPanel from "@/app/components/UploadPanel";
import type { UploadedFile } from "@/lib/api";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const CLIP: UploadedFile = {
  id: "aaaaaaaaaaaa",
  name: "beach.mp4",
  kind: "video",
  seconds: 12.4,
  size: 2_400_000,
  has_thumbnail: true,
};
const SONG: UploadedFile = {
  id: "bbbbbbbbbbbb",
  name: "song.mp3",
  kind: "music",
  seconds: 95,
  size: 3_000_000,
  has_thumbnail: false,
};

// A pretend upload channel (XMLHttpRequest). Each upload waits until the test
// calls finish(), so the test can look at the progress bar first.
class FakeXHR {
  static sent: FakeXHR[] = [];
  upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  status = 0;
  responseText = "";
  file: File | null = null;
  open() {}
  send(form: FormData) {
    this.file = form.get("file") as File;
    FakeXHR.sent.push(this);
  }
  progress(fraction: number) {
    this.upload.onprogress?.({ lengthComputable: true, loaded: fraction * 100, total: 100 } as ProgressEvent);
  }
  finish(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

const ACCEPTED = [".mp4", ".mov", ".webm", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".mp3", ".wav", ".m4a"];

// A pretend backend for the list and delete calls.
function fakeBackend(initial: UploadedFile[], options: { deleteFails?: boolean } = {}) {
  const files = [...initial];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/uploads" && method === "GET") {
      const clip_seconds = files.filter((f) => f.kind !== "music").reduce((t, f) => t + f.seconds, 0);
      return json({
        files,
        clip_seconds,
        max_clip_seconds: 90,
        accepted_extensions: ACCEPTED,
        max_upload_bytes: 500 * 1024 * 1024,
      });
    }
    if (url.startsWith("/api/uploads/") && method === "DELETE") {
      if (options.deleteFails) {
        return json({ detail: "That file was not found. It may already be deleted." }, 404);
      }
      files.splice(files.findIndex((f) => url.endsWith(f.id)), 1);
      return new Response(null, { status: 204 });
    }
    throw new Error(`Unexpected call: ${method} ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  FakeXHR.sent = [];
  vi.stubGlobal("XMLHttpRequest", FakeXHR);
  return { files, fetchMock };
}

describe("chat half", () => {
  it("shows a welcome message", () => {
    render(<ChatPanel />);
    expect(screen.getByText(/Upload your clips/)).toBeInTheDocument();
  });

  it("shows the user's message and explains editing comes later", async () => {
    render(<ChatPanel />);
    await userEvent.type(screen.getByLabelText("Message"), "Add a title please");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(screen.getByText("Add a title please")).toBeInTheDocument();
    expect(screen.getByText(/AI editing arrives in a later step/)).toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toHaveValue("");
  });

  it("sends with Enter, and Shift+Enter makes a new line", async () => {
    render(<ChatPanel />);
    const box = screen.getByLabelText("Message");
    await userEvent.type(box, "line one{Shift>}{Enter}{/Shift}line two");
    expect(box).toHaveValue("line one\nline two");
    await userEvent.type(box, "{Enter}");
    expect(screen.getByText(/line one/)).toBeInTheDocument();
    expect(box).toHaveValue("");
  });

  it("does not send an empty message", () => {
    render(<ChatPanel />);
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
});

describe("uploads half", () => {
  it("lists uploaded files with length, size and total", async () => {
    fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);

    expect(await screen.findByText("beach.mp4")).toBeInTheDocument();
    expect(screen.getByText("0:12 · 2.3 MB")).toBeInTheDocument();
    expect(screen.getByText("1:35 · 2.9 MB")).toBeInTheDocument();
    expect(screen.getByText("Clips: 0:12 of 1:30")).toBeInTheDocument(); // music not counted
  });

  it("shows a preview for clips and an icon for music", async () => {
    fakeBackend([CLIP, SONG]);
    const { container } = render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    expect(container.querySelector("img.thumb")).toHaveAttribute(
      "src",
      "/api/uploads/aaaaaaaaaaaa/thumbnail"
    );
    expect(screen.getByText("♪")).toBeInTheDocument();
  });

  it("shows the size limit from the backend", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    expect(await screen.findByText(/Up to 500 MB each/)).toBeInTheDocument();
  });

  it("labels pictures and shows their length", async () => {
    fakeBackend([{ ...CLIP, id: "dddddddddddd", name: "photo.jpg", kind: "picture", seconds: 3 }]);
    render(<UploadPanel />);
    expect(await screen.findByText("Picture · 0:03 · 2.3 MB")).toBeInTheDocument();
  });

  it("says when there are no files yet", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    expect(await screen.findByText("No files yet.")).toBeInTheDocument();
  });

  it("uploads a chosen file with a progress bar, then lists it", async () => {
    const { files } = fakeBackend([]);
    render(<UploadPanel />);
    await screen.findByText("No files yet.");

    const file = new File(["video bytes"], "party.mp4", { type: "video/mp4" });
    await userEvent.upload(screen.getByLabelText("Choose files to upload"), file);

    const bar = await screen.findByLabelText("Uploading party.mp4");
    const xhr = FakeXHR.sent[0];
    expect(xhr.file?.name).toBe("party.mp4");
    act(() => xhr.progress(0.5));
    expect(bar).toHaveValue(0.5);

    const saved = { ...CLIP, id: "cccccccccccc", name: "party.mp4" };
    files.push(saved);
    await act(async () => xhr.finish(201, saved));

    expect(await screen.findByText("party.mp4")).toBeInTheDocument();
    expect(screen.queryByLabelText("Uploading party.mp4")).not.toBeInTheDocument();
  });

  it("shows the backend's message when an upload is refused", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    await screen.findByText("No files yet.");

    const file = new File(["x"], "long.mp4", { type: "video/mp4" });
    await userEvent.upload(screen.getByLabelText("Choose files to upload"), file);
    await screen.findByLabelText("Uploading long.mp4");
    await act(async () =>
      FakeXHR.sent[0].finish(400, { detail: "Adding this would make your clips 1:40 long." })
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("1:40 long");
    await userEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("refuses unsupported and too-big files without uploading them", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    await screen.findByText("No files yet.");

    const notes = new File(["hi"], "notes.txt", { type: "text/plain" });
    const huge = new File(["x"], "huge.mp4", { type: "video/mp4" });
    Object.defineProperty(huge, "size", { value: 600 * 1024 * 1024 });
    // applyAccept: false lets the test pick a file the picker would normally hide
    await userEvent.upload(screen.getByLabelText("Choose files to upload"), [notes, huge], {
      applyAccept: false,
    });

    const alerts = await screen.findAllByRole("alert");
    expect(alerts[0]).toHaveTextContent("isn't supported");
    expect(alerts[1]).toHaveTextContent("too big");
    expect(FakeXHR.sent).toHaveLength(0);
  });

  it("explains when the app is not running during an upload", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    await screen.findByText("No files yet.");
    await userEvent.upload(
      screen.getByLabelText("Choose files to upload"),
      new File(["x"], "clip.mp4", { type: "video/mp4" })
    );
    await screen.findByLabelText("Uploading clip.mp4");
    await act(async () => FakeXHR.sent[0].onerror?.());
    expect(await screen.findByRole("alert")).toHaveTextContent("backend is not answering");
  });

  it("keeps a delete error on screen", async () => {
    fakeBackend([CLIP], { deleteFails: true });
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Delete beach.mp4" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("may already be deleted");
  });

  it("deletes a file", async () => {
    const { fetchMock } = fakeBackend([CLIP]);
    render(<UploadPanel />);
    const row = (await screen.findByText("beach.mp4")).closest("li")!;
    await userEvent.click(within(row).getByRole("button", { name: "Delete beach.mp4" }));

    expect(await screen.findByText("No files yet.")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/uploads/aaaaaaaaaaaa",
      expect.objectContaining({ method: "DELETE" })
    );
  });
});
