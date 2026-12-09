import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import ChatPanel from "@/app/components/ChatPanel";
import MainScreen from "@/app/components/MainScreen";
import UploadPanel from "@/app/components/UploadPanel";
import { toTextItems } from "@/app/components/TextItemsEditor";
import { toPieces, usablePieces } from "@/app/components/PiecesEditor";
import { forgetAppVersion, type ChatReply, type ChatSettings, type UploadedFile } from "@/lib/api";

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

// A whole clip as one piece of the video: from its start to its end, at normal speed.
// How a piece looks when nobody chose otherwise.
const FITS = { fit: "fit", keep: "centre" };

function whole(file: UploadedFile) {
  return { clip: file.id, start: 0, end: file.seconds, speed: 1 };
}

const ACCEPTED = [".mp4", ".mov", ".webm", ".mkv", ".jpg", ".jpeg", ".png", ".webp", ".mp3", ".wav", ".m4a"];

const TRANSITIONS = ["none", "fade", "dissolve", "slideleft", "wipeleft"];

type Job = { state: string; progress: number; video: string | null; message: string | null };
const IDLE: Job = { state: "idle", progress: 0, video: null, message: null };

type CaptionJobAnswer = {
  state: string;
  progress: number;
  message: string | null;
  language: string | null;
  captions: { text: string; start: number; end: number }[];
  clips: string[];
  pieces?: { clip: string; start: number; end: number; speed: number }[];
  transitions: string[];
};
const CAPTIONS_IDLE: CaptionJobAnswer = {
  state: "idle", progress: 0, message: null, language: null, captions: [],
  clips: [], transitions: [],
};

// A chat answer: a reply that changes nothing, unless given.
function chatReply(answer: Partial<ChatReply> = {}): ChatReply {
  return { reply: "Hi!", edit: null, action: "none", note: null, ...answer };
}

// A pretend backend for the list, order, delete, video, captions and chat calls.
// `jobs` / `captionJobs` are the answers to "how is it going?", one after another;
// `chat` the chat's answers (a string is an error message), one after another.
function fakeBackend(
  initial: UploadedFile[],
  options: {
    deleteFails?: boolean;
    jobs?: Job[];
    captionJobs?: CaptionJobAnswer[];
    findFails?: boolean;
    maxTextItems?: number;
    chat?: (ChatReply | string)[];
    chatWaitsFor?: Promise<void>;
    watchMessage?: string;
  } = {}
) {
  const files = [...initial];
  const jobs = [...(options.jobs ?? [])];
  const captionJobs = [...(options.captionJobs ?? [])];
  const chat = [...(options.chat ?? [])];
  let job = IDLE;
  let captionJob = CAPTIONS_IDLE;
  const listing = () => {
    const clip_seconds = files.filter((f) => f.kind !== "music").reduce((t, f) => t + f.seconds, 0);
    return json({
      files,
      clip_seconds,
      max_clip_seconds: 90,
      accepted_extensions: ACCEPTED,
      max_upload_bytes: 500 * 1024 * 1024,
      transitions: TRANSITIONS,
      transition_seconds: 0.5,
      text_styles: ["bold", "clean", "highlight"],
      max_text_chars: 80,
      max_text_items: options.maxTextItems ?? 10,
      music_levels: ["quiet", "medium", "loud"],
      default_music_level: "medium",
      watch_message: options.watchMessage ?? null,
    });
  };
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/uploads" && method === "GET") return listing();
    if (url === "/api/uploads/order" && method === "PUT") {
      const ids: string[] = JSON.parse(init!.body as string).ids;
      files.sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id));
      return listing();
    }
    if (url === "/api/video" && method === "GET") {
      if (jobs.length) job = jobs.shift()!;
      return json(job);
    }
    if (url === "/api/video" && method === "POST") {
      job = { ...IDLE, state: "running" };
      return json(job, 202);
    }
    if (url === "/api/captions" && method === "GET") {
      if (captionJobs.length) captionJob = captionJobs.shift()!;
      return json(captionJob);
    }
    if (url === "/api/captions" && method === "POST") {
      if (options.findFails) {
        return json({ detail: "One of the clips was not found. Please refresh the page and try again." }, 400);
      }
      const body = JSON.parse(init!.body as string);
      captionJob = {
        ...CAPTIONS_IDLE, state: "preparing", pieces: body.pieces,
        clips: body.pieces.map((p: { clip: string }) => p.clip), transitions: body.transitions,
      };
      return json(captionJob, 202);
    }
    if (url === "/api/chat" && method === "POST") {
      await options.chatWaitsFor;
      const answer = chat.shift() ?? chatReply();
      return typeof answer === "string" ? json({ detail: answer }, 400) : json(answer);
    }
    if (url.startsWith("/api/uploads/") && url.endsWith("/summary") && method === "POST") {
      const file = files.find((f) => url === `/api/uploads/${f.id}/summary`)!;
      Object.assign(file, { summary_state: "waiting", summary: null, summary_message: null });
      return listing();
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

// The video settings are in tabs (Text, Captions, Music, Transition): open one
// the way a user would. A tab's name can end with a hint, like "Transition Fade".
async function openTab(name: string) {
  await userEvent.click(await screen.findByRole("tab", { name: new RegExp(`^${name}`) }));
}

describe("layout: timeline, video length, tabs", () => {
  const LONG = { ...CLIP, id: "111111111111", name: "long.mp4", seconds: 15.05 };
  const SHORT = { ...CLIP, id: "222222222222", name: "short.mp4", seconds: 5.09 };

  it("shows one timeline block per clip, sized by its length (music left out)", async () => {
    fakeBackend([LONG, SHORT, SONG]);
    const { container } = render(<UploadPanel />);
    await screen.findByText("long.mp4");
    const blocks = Array.from(container.querySelectorAll<HTMLElement>(".timeline-block"));
    expect(blocks).toHaveLength(2);
    const widths = blocks.map((b) => parseFloat(b.style.width));
    expect(widths[0]).toBeCloseTo((15.05 / 90) * 100, 1);
    expect(widths[1]).toBeCloseTo((5.09 / 90) * 100, 1);
  });

  it("shows the video length the way players do: 15.05 + 5.09 - 0.5 s fade = 0:19", async () => {
    fakeBackend([LONG, SHORT]);
    render(<UploadPanel />);
    const length = await screen.findByText("Video length");
    expect(length.parentElement).toHaveTextContent("0:19");
  });

  it("a straight cut takes nothing off the length", async () => {
    fakeBackend([LONG, SHORT]);
    render(<UploadPanel />);
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "none");
    expect(screen.getByText("Video length").parentElement).toHaveTextContent("0:20");
    expect(screen.getByRole("tab", { name: /^Transition/ })).toHaveTextContent("Cut");
  });

  it("tabs show what is set: text count, music on", async () => {
    fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Add text" }));
    await userEvent.click(screen.getByRole("button", { name: "+ Add text" }));
    expect(screen.getByRole("tab", { name: /^Text/ })).toHaveTextContent("Text2");
    await openTab("Music");
    await userEvent.selectOptions(screen.getByLabelText("Song"), "song.mp3");
    expect(screen.getByRole("tab", { name: /^Music/ })).toHaveTextContent("MusicOn");
  });

  it("Home and End go to the first and last tab, and every tab points at a real panel", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    const text = await screen.findByRole("tab", { name: /^Text/ });
    text.focus();
    await userEvent.keyboard("{End}");
    expect(screen.getByRole("tab", { name: /^Pieces/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Home}");
    expect(text).toHaveAttribute("aria-selected", "true");
    for (const tab of screen.getAllByRole("tab")) {
      expect(document.getElementById(tab.getAttribute("aria-controls")!)).not.toBeNull();
    }
  });

  it("moves between tabs with the left and right arrow keys", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    const text = await screen.findByRole("tab", { name: /^Text/ });
    expect(text).toHaveAttribute("aria-selected", "true");
    text.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /^Captions/ })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{ArrowLeft}{ArrowLeft}"); // past Text, round to the last tab
    expect(screen.getByRole("tab", { name: /^Pieces/ })).toHaveAttribute("aria-selected", "true");
  });

  it("lists music last, in its own Music group, even if it was uploaded first", async () => {
    fakeBackend([SONG, CLIP]);
    render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    const names = Array.from(document.querySelectorAll(".file-list .file-name")).map(
      (el) => el.textContent
    );
    expect(names).toEqual(["beach.mp4", "song.mp3"]);
    expect(screen.getByRole("heading", { name: "Music" })).toBeInTheDocument();
  });

  it("uploads a file dragged in from outside the page", async () => {
    fakeBackend([CLIP]);
    const { container } = render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    const area = container.querySelector(".files")!;
    const file = new File(["video bytes"], "dropped.mp4", { type: "video/mp4" });
    fireEvent.dragOver(area, { dataTransfer: { types: ["Files"], files: [file] } });
    fireEvent.drop(area, { dataTransfer: { types: ["Files"], files: [file] } });
    expect(await screen.findByLabelText("Uploading dropped.mp4")).toBeInTheDocument();
  });

  it("does not upload things dragged on the page itself (previews, text, links)", async () => {
    fakeBackend([CLIP]);
    const { container } = render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    // Previews can't be dragged at all, so they can't be dropped back in.
    expect(container.querySelector("img.thumb")).toHaveAttribute("draggable", "false");
    // Text or a link dragged on the page carries no files: nothing is uploaded.
    const area = container.querySelector(".files")!;
    fireEvent.drop(area, { dataTransfer: { types: ["text/plain", "text/uri-list"], files: [] } });
    expect(FakeXHR.sent).toHaveLength(0);
  });

  it("accepts a file dropped anywhere in the files half, e.g. on the timeline", async () => {
    fakeBackend([CLIP]);
    const { container } = render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    const timeline = container.querySelector(".timeline")!;
    const file = new File(["video bytes"], "on-timeline.mp4", { type: "video/mp4" });
    fireEvent.drop(timeline, { dataTransfer: { types: ["Files"], files: [file] } });
    expect(await screen.findByLabelText("Uploading on-timeline.mp4")).toBeInTheDocument();
  });

  it("a file dropped elsewhere on the page doesn't make the browser leave the app", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await screen.findByText("beach.mp4");
    // fireEvent returns false when the drop was prevented (the browser won't open the file).
    const opened = fireEvent.drop(document.body, {
      dataTransfer: { types: ["Files"], files: [new File(["x"], "a.mp4")] },
    });
    expect(opened).toBe(false);
  });

  it("with no files: a big choose-files area and no small Add files button", async () => {
    fakeBackend([]);
    render(<UploadPanel />);
    expect(await screen.findByRole("button", { name: "Choose files" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "+ Add files" })).not.toBeInTheDocument();
  });
});

const START: ChatSettings = {
  transition: "fade", pieces: null, texts: [], music: null, caption_style: "clean", quality: "best", captions_ready: false,
};

describe("chat half", () => {
  it("shows a welcome message", () => {
    render(<ChatPanel current={START} onReply={() => {}} />);
    expect(screen.getByText(/I'm your video buddy/)).toBeInTheDocument();
  });

  it("sends with Enter, and Shift+Enter makes a new line", async () => {
    fakeBackend([]);
    render(<ChatPanel current={START} onReply={() => {}} />);
    const box = screen.getByLabelText("Message");
    await userEvent.type(box, "line one{Shift>}{Enter}{/Shift}line two");
    expect(box).toHaveValue("line one\nline two");
    await userEvent.type(box, "{Enter}");
    expect(screen.getByText(/line one/)).toBeInTheDocument();
    expect(box).toHaveValue("");
  });

  it("does not send an empty message", () => {
    render(<ChatPanel current={START} onReply={() => {}} />);
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
});

describe("the chat does the work", () => {
  it("moves on to the next waiting line every 2 seconds while it waits", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let answer = () => {};
      fakeBackend([CLIP], { chatWaitsFor: new Promise<void>((resolve) => (answer = resolve)) });
      render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
      await screen.findByText("beach.mp4");
      fireEvent.change(screen.getByLabelText("Message"), { target: { value: "make it" } });
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      expect(screen.getByText("Reading your message…")).toBeInTheDocument();
      await act(async () => vi.advanceTimersByTime(2000));
      expect(screen.getByText("Looking at your clips…")).toBeInTheDocument();
      await act(async () => vi.advanceTimersByTime(10000));
      expect(screen.getByText("Almost there…")).toBeInTheDocument(); // the last one stays
      await act(async () => answer());
      await screen.findByText("Hi!");
    } finally {
      vi.useRealTimers();
    }
  });

  const SECOND: UploadedFile = { ...CLIP, id: "cccccccccccc", name: "sunset.png", kind: "picture", seconds: 3 };

  function renderPage() {
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
  }

  async function say(text: string) {
    await userEvent.type(screen.getByLabelText("Message"), text);
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
  }

  function calls(fetchMock: ReturnType<typeof vi.fn>, url: string, method: string) {
    return fetchMock.mock.calls
      .map(([u, init], index) => ({ u, init: init as RequestInit | undefined, index }))
      .filter(({ u, init }) => u === url && (init?.method ?? "GET") === method)
      .map(({ init, index }) => ({ body: JSON.parse((init!.body as string) ?? "null"), index }));
  }

  it("shows Claude's reply to a question and changes nothing", async () => {
    const { fetchMock } = fakeBackend([CLIP], {
      chat: [chatReply({ reply: "I can join clips, add text, captions and music." })],
    });
    renderPage();
    await screen.findByText("beach.mp4");
    await say("What can you do?");
    expect(await screen.findByText("I can join clips, add text, captions and music.")).toBeInTheDocument();
    expect(screen.getByText("What can you do?")).toBeInTheDocument();
    expect(calls(fetchMock, "/api/video", "POST")).toHaveLength(0);
    expect(calls(fetchMock, "/api/uploads/order", "PUT")).toHaveLength(0);
  });

  it("sends the current settings, and shows waiting lines with Send off while it waits", async () => {
    let answer = () => {};
    const { fetchMock } = fakeBackend([CLIP, SONG], {
      chatWaitsFor: new Promise<void>((resolve) => (answer = resolve)),
    });
    renderPage();
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "wipeleft");
    await openTab("Music");
    await userEvent.selectOptions(screen.getByLabelText("Song"), SONG.id);
    await say("Make it shorter");

    expect(screen.getByText("Reading your message…")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Message"), "more");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(calls(fetchMock, "/api/chat", "POST")[0].body).toEqual({
      messages: [{ role: "user", content: "Make it shorter" }],
      current: {
        transition: "wipeleft",
        pieces: null, // not cut: whole clips
        texts: [],
        music: { id: SONG.id, volume: "medium" },
        caption_style: "clean",
        quality: "best",
        captions_ready: false,
      },
    });
    await act(async () => answer());
    expect(await screen.findByText("Hi!")).toBeInTheDocument();
    expect(screen.queryByText("Reading your message…")).not.toBeInTheDocument();
  });

  it("remembers the conversation, with notes, until the page is refreshed", async () => {
    const { fetchMock } = fakeBackend([CLIP], {
      chat: [
        chatReply({ reply: "Sure, here it is.", note: "Hmm, I couldn't do that one: Each text can be up to 80 characters." }),
        chatReply({ reply: "Okay." }),
      ],
    });
    renderPage();
    await screen.findByText("beach.mp4");
    await say("Add a very long title");
    expect(await screen.findByText(/Each text can be up to 80 characters/)).toBeInTheDocument();
    await say("Shorter then");
    await screen.findByText("Okay.");
    expect(calls(fetchMock, "/api/chat", "POST")[1].body.messages).toEqual([
      { role: "user", content: "Add a very long title" },
      {
        role: "assistant",
        content: "Sure, here it is.\n(Hmm, I couldn't do that one: Each text can be up to 80 characters.)",
      },
      { role: "user", content: "Shorter then" },
    ]);
  });

  it("shows a problem in plain words and leaves it out of the conversation", async () => {
    const { fetchMock } = fakeBackend([CLIP], {
      chat: ["Claude is busy right now. Please wait a minute and try again."],
    });
    renderPage();
    await screen.findByText("beach.mp4");
    await say("Make it fade");
    expect(await screen.findByRole("alert")).toHaveTextContent("Claude is busy right now");
    await say("Make it fade");
    await screen.findByText("Hi!");
    expect(calls(fetchMock, "/api/chat", "POST")[1].body.messages).toEqual([
      { role: "user", content: "Make it fade" },
    ]);
  });

  it("fills in the settings, puts the clips in order, then makes the video", async () => {
    const { fetchMock } = fakeBackend([CLIP, SECOND, SONG], {
      chat: [
        chatReply({
          reply: "Sunset first, a dissolve, a title and quiet music. Making it now.",
          edit: {
            clip_order: [SECOND.id, CLIP.id],
            transition: "dissolve",
            texts: [{ text: "Summer trip", style: "highlight", start: 0, end: 4.5 }],
            music: { id: SONG.id, volume: "quiet" },
            remove_music: false,
            caption_style: null,
            quality: "smallest",
          },
          action: "make_video",
        }),
      ],
    });
    renderPage();
    await screen.findByText("beach.mp4");
    await say("Sunset first, dissolve, title Summer trip, quiet music, make it");

    await waitFor(() => expect(calls(fetchMock, "/api/video", "POST")).toHaveLength(1));
    const [reorder] = calls(fetchMock, "/api/uploads/order", "PUT");
    const [video] = calls(fetchMock, "/api/video", "POST");
    expect(reorder.body.ids).toEqual([SECOND.id, CLIP.id, SONG.id]); // music stays last
    expect(reorder.index).toBeLessThan(video.index); // the order is saved first
    expect(video.body).toEqual({
      pieces: [whole(SECOND), whole(CLIP)],
      transitions: ["dissolve"],
      texts: [{ text: "Summer trip", style: "highlight", start: 0, end: 4.5 }],
      music: { id: SONG.id, volume: "quiet" },
      quality: "smallest",
      local_time: expect.stringMatching(/^\d{8}-\d{6}$/),
    });
    expect(screen.getByLabelText("File size")).toHaveValue("smallest");

    // The settings are on screen, so the user can see and change them.
    expect(screen.getByRole("tab", { name: /^Transition\s*Dissolve$/ })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /^Text\s*1$/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Text 1")).toHaveValue("Summer trip");
    const names = screen.getAllByText(/beach\.mp4|sunset\.png/).map((el) => el.textContent);
    expect(names).toEqual(["sunset.png", "beach.mp4"]);
    // Followed once: no second video.
    await screen.findByText(/Making it now/);
    expect(calls(fetchMock, "/api/video", "POST")).toHaveLength(1);
  });

  it("removes the music and all text when asked", async () => {
    const { fetchMock } = fakeBackend([CLIP, SONG], {
      chat: [
        chatReply({
          edit: {
            clip_order: [CLIP.id], transition: null, texts: [], music: null,
            remove_music: true, caption_style: null,
          },
          action: "make_video",
        }),
      ],
    });
    renderPage();
    await openTab("Music");
    await userEvent.selectOptions(screen.getByLabelText("Song"), SONG.id);
    await openTab("Text");
    await userEvent.click(screen.getByRole("button", { name: "+ Add text" }));
    await userEvent.type(screen.getByLabelText("Text 1"), "Old title");
    await say("No music and no text, make it");

    await waitFor(() => expect(calls(fetchMock, "/api/video", "POST")).toHaveLength(1));
    const [video] = calls(fetchMock, "/api/video", "POST");
    expect(video.body.texts).toEqual([]);
    expect(video.body.music).toBeUndefined();
    expect(video.body.transitions).toEqual([]); // one clip, no joins
    expect(calls(fetchMock, "/api/uploads/order", "PUT")).toHaveLength(0); // already in order
  });

  it("starts finding the words and opens Captions, but makes no video", async () => {
    const { fetchMock } = fakeBackend([CLIP, SECOND], {
      chat: [
        chatReply({
          reply: "Listening for the words now. Check them, then tell me to make it.",
          edit: {
            clip_order: null, transition: "none", texts: null, music: null,
            remove_music: false, caption_style: "bold",
          },
          action: "find_captions",
        }),
      ],
    });
    renderPage();
    await screen.findByText("beach.mp4");
    await say("Add captions in bold");

    await waitFor(() => expect(calls(fetchMock, "/api/captions", "POST")).toHaveLength(1));
    expect(calls(fetchMock, "/api/captions", "POST")[0].body).toEqual({
      pieces: [whole(CLIP), whole(SECOND)],
      transitions: ["none"],
    });
    expect(screen.getByRole("tab", { name: /^Captions/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Caption style")).toHaveValue("bold");
    expect(calls(fetchMock, "/api/video", "POST")).toHaveLength(0);
  });
});

describe("make video bar", () => {
  it("offers the five transition styles, with Fade chosen", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await openTab("Transition");
    const menu = screen.getByLabelText("Between clips");
    expect(within(menu).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "No transition (straight cut)", "Fade", "Dissolve", "Slide left", "Wipe left",
    ]);
    expect(menu).toHaveValue("fade");
  });

  it("can't make a video with no clips (music alone isn't enough)", async () => {
    fakeBackend([SONG]);
    render(<UploadPanel />);
    expect(await screen.findByRole("button", { name: "Make video" })).toBeDisabled();
    expect(screen.getByText("Upload a clip or picture to make a video.")).toBeInTheDocument();
  });

  it("sends the clips in order with the chosen style, shows progress, then the link", async () => {
    const second = { ...CLIP, id: "eeeeeeeeeeee", name: "second.mp4" };
    const { fetchMock } = fakeBackend([CLIP, SONG, second], {
      jobs: [
        IDLE,
        { state: "running", progress: 0.4, video: null, message: null },
        { state: "done", progress: 1, video: "video-20261206-120000.mp4", message: null },
      ],
    });
    render(<UploadPanel />);
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "wipeleft");
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));

    const sent = fetchMock.mock.calls.find(
      ([url, init]) => url === "/api/video" && init?.method === "POST"
    )!;
    expect(JSON.parse(sent[1]!.body as string)).toEqual({
      pieces: [whole(CLIP), whole(second)], // music left out
      transitions: ["wipeleft"],
      texts: [],
      quality: "best", // the file size, unless the user picks a smaller one
      local_time: expect.stringMatching(/^\d{8}-\d{6}$/), // names the video by the user's clock
    });
    expect(screen.getByRole("button", { name: "Make video" })).toBeDisabled();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Delete beach.mp4" })).toBeDisabled()
    );

    expect(await screen.findByText("Making your video… 40%", {}, { timeout: 3000 })).toBeInTheDocument();
    // The player opens by itself when the video is ready.
    expect(await screen.findByRole("dialog", { name: "Your video" }, { timeout: 3000 })).toBeInTheDocument();
    expect(screen.getByText(/Your video is ready/)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Delete beach.mp4" })).toBeEnabled()
    );
  });

  it("shows a plain message if the video fails", async () => {
    fakeBackend([CLIP], {
      jobs: [IDLE, { state: "failed", progress: 0, video: null, message: "The video couldn't be made." }],
    });
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Make video" }));
    expect(await screen.findByRole("alert", {}, { timeout: 3000 })).toHaveTextContent(
      "couldn't be made"
    );
  });

  it("after a refresh, offers the newest video without opening it", async () => {
    fakeBackend([CLIP], {
      jobs: [{ state: "done", progress: 1, video: "video-20261206-120000.mp4", message: null }],
    });
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Watch video" }));
    expect(screen.getByRole("dialog", { name: "Your video" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Make video" })).toBeEnabled();
  });

  it("after a refresh, doesn't show an old failure again", async () => {
    fakeBackend([CLIP], {
      jobs: [{ state: "failed", progress: 0, video: null, message: "The video couldn't be made." }],
    });
    render(<UploadPanel />);
    await screen.findByRole("button", { name: "Make video" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("picks up a video that was already being made after a refresh", async () => {
    fakeBackend([CLIP], { jobs: [{ state: "running", progress: 0.7, video: null, message: null }] });
    render(<UploadPanel />);
    expect(await screen.findByText("Making your video… 70%")).toBeInTheDocument();
  });
});

describe("text on video", () => {
  function sentPlan(fetchMock: ReturnType<typeof vi.fn>) {
    const call = fetchMock.mock.calls.find(
      ([url, init]) => url === "/api/video" && (init as RequestInit)?.method === "POST"
    )!;
    return JSON.parse((call[1] as RequestInit).body as string);
  }

  it("starts with no text, and offers the three ready styles", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Add text" }));
    const style = screen.getByLabelText("Style of text 1");
    expect(within(style).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Bold (big, centre)", "Clean (dark bar, bottom)", "Highlight (yellow box, top)",
    ]);
  });

  it("sends each text with its style and times; empty 'to' means until the end", async () => {
    const { fetchMock } = fakeBackend([CLIP]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Add text" }));
    await userEvent.type(screen.getByLabelText("Text 1"), "Day 1: 100%");
    await userEvent.type(screen.getByLabelText("Text 1 ends at (seconds)"), "3");
    await userEvent.click(screen.getByRole("button", { name: "+ Add text" }));
    await userEvent.type(screen.getByLabelText("Text 2"), "Follow for more");
    await userEvent.selectOptions(screen.getByLabelText("Style of text 2"), "highlight");
    await userEvent.type(screen.getByLabelText("Text 2 starts at (seconds)"), "2.5");
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));

    expect(sentPlan(fetchMock).texts).toEqual([
      { text: "Day 1: 100%", style: "bold", start: 0, end: 3 },
      { text: "Follow for more", style: "highlight", start: 2.5, end: null },
    ]);
  });

  it("removes a text", async () => {
    const { fetchMock } = fakeBackend([CLIP]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Add text" }));
    await userEvent.type(screen.getByLabelText("Text 1"), "Gone soon");
    await userEvent.click(screen.getByRole("button", { name: "Remove text 1" }));
    expect(screen.queryByLabelText("Text 1")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentPlan(fetchMock).texts).toEqual([]);
  });

  it("can't add more texts than the backend allows", async () => {
    fakeBackend([CLIP], { maxTextItems: 2 });
    render(<UploadPanel />);
    const add = await screen.findByRole("button", { name: "+ Add text" });
    await userEvent.click(add);
    await userEvent.click(add);
    expect(add).toBeDisabled();
  });

  it("refuses impossible times with a plain message (the browser's number box empties most)", () => {
    const row = { key: 1, text: "Hi", style: "bold", from: "1e999", to: "" };
    expect(() => toTextItems([row])).toThrow("Text times must be seconds");
    expect(toTextItems([{ ...row, from: "" }])).toEqual([
      { text: "Hi", style: "bold", start: 0, end: null },
    ]);
  });

  it("limits each text to the backend's number of characters", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "+ Add text" }));
    expect(screen.getByLabelText("Text 1")).toHaveAttribute("maxLength", "80");
  });
});

describe("captions from the voice", () => {
  const SPEECH = { ...CLIP, id: "ffffffffffff", name: "talk.mp4" };
  const FOUND: CaptionJobAnswer = {
    state: "done", progress: 1, message: null, language: "en",
    captions: [
      { text: "Hello everyone.", start: 0, end: 1.4 },
      { text: "Welcom to my", start: 1.6, end: 2.6 },
    ],
    clips: ["ffffffffffff"], pieces: [whole(SPEECH)], transitions: [],
  };
  const DOWNLOADING: CaptionJobAnswer = {
    ...CAPTIONS_IDLE, state: "preparing",
    message: "Downloading the speech model (about 145 MB). This happens only the first time, please wait…",
  };
  const LISTENING: CaptionJobAnswer = { ...CAPTIONS_IDLE, state: "listening", progress: 0.5 };

  function postedTo(fetchMock: ReturnType<typeof vi.fn>, address: string) {
    const call = fetchMock.mock.calls.find(
      ([url, init]) => url === address && (init as RequestInit)?.method === "POST"
    )!;
    return JSON.parse((call[1] as RequestInit).body as string);
  }

  it("finds the words: download note, listening progress, then an editable list", async () => {
    const { fetchMock } = fakeBackend([SPEECH], {
      captionJobs: [CAPTIONS_IDLE, DOWNLOADING, LISTENING, FOUND],
    });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    expect(postedTo(fetchMock, "/api/captions")).toEqual({ pieces: [whole(SPEECH)], transitions: [] });

    expect(await screen.findByText(/Downloading the speech model/, {}, { timeout: 3000 })).toBeInTheDocument();
    expect(await screen.findByText("Listening to your video… 50%", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(await screen.findByLabelText("Caption 1", {}, { timeout: 3000 })).toHaveValue("Hello everyone.");
    expect(screen.getByText(/Heard: English/)).toBeInTheDocument();
    expect(screen.getByText("0:02–0:03")).toBeInTheDocument();
  });

  it("sends the corrected captions with the video, in the chosen style", async () => {
    const { fetchMock } = fakeBackend([SPEECH], { captionJobs: [CAPTIONS_IDLE, FOUND] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    const second = await screen.findByLabelText("Caption 2", {}, { timeout: 3000 });
    await userEvent.clear(second);
    await userEvent.type(second, "Welcome to my");
    await userEvent.selectOptions(screen.getByLabelText("Caption style"), "highlight");
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));

    expect(postedTo(fetchMock, "/api/video").captions).toEqual({
      style: "highlight",
      lines: [
        { text: "Hello everyone.", start: 0, end: 1.4 },
        { text: "Welcome to my", start: 1.6, end: 2.6 },
      ],
    });
  });

  it("removes a caption", async () => {
    const { fetchMock } = fakeBackend([SPEECH], { captionJobs: [CAPTIONS_IDLE, FOUND] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await userEvent.click(await screen.findByRole("button", { name: "Remove caption 1" }, { timeout: 3000 }));
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(postedTo(fetchMock, "/api/video").captions.lines).toEqual([
      { text: "Welcom to my", start: 1.6, end: 2.6 },
    ]);
  });

  it("says clearly when there is no speech", async () => {
    fakeBackend([CLIP], {
      captionJobs: [CAPTIONS_IDLE, {
        ...CAPTIONS_IDLE, state: "no_speech", progress: 1,
        message: "We couldn't hear any speech in your video, so no captions were added.",
      }],
    });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    expect(await screen.findByRole("alert", {}, { timeout: 3000 })).toHaveTextContent(
      "couldn't hear any speech"
    );
  });

  it("sets captions aside when the clips change, and doesn't send them", async () => {
    const TWO_FOUND = {
      ...FOUND, clips: [SPEECH.id, CLIP.id], pieces: [whole(SPEECH), whole(CLIP)], transitions: ["fade"],
    };
    const { fetchMock } = fakeBackend([SPEECH, CLIP], { captionJobs: [CAPTIONS_IDLE, TWO_FOUND] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await screen.findByLabelText("Caption 1", {}, { timeout: 3000 });
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "dissolve");
    await openTab("Captions");

    expect(screen.getByText(/Your clips changed — please find the words again/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Caption 1")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(postedTo(fetchMock, "/api/video").captions).toBeUndefined();
  });

  it("still notices changed clips after a page refresh in the middle of listening", async () => {
    const TWO_FOUND = {
      ...FOUND, clips: [SPEECH.id, CLIP.id], pieces: [whole(SPEECH), whole(CLIP)], transitions: ["fade"],
    };
    const STILL_LISTENING = { ...TWO_FOUND, state: "listening", progress: 0.5, captions: [] };
    fakeBackend([SPEECH, CLIP], { captionJobs: [STILL_LISTENING, TWO_FOUND] });
    render(<UploadPanel />); // as if the page was just refreshed
    await openTab("Captions");
    await screen.findByLabelText("Caption 1", {}, { timeout: 3000 });
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "wipeleft");
    await openTab("Captions");
    expect(screen.getByText(/Your clips changed/)).toBeInTheDocument();
  });

  it("keeps the user's corrections if searching again is refused", async () => {
    const options = { captionJobs: [CAPTIONS_IDLE, FOUND], findFails: false };
    fakeBackend([SPEECH], options);
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    const second = await screen.findByLabelText("Caption 2", {}, { timeout: 3000 });
    await userEvent.clear(second);
    await userEvent.type(second, "Welcome to my");

    options.findFails = true; // e.g. a clip went missing
    await userEvent.click(screen.getByRole("button", { name: "Find the words again" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("refresh the page");
    expect(screen.getByLabelText("Caption 2")).toHaveValue("Welcome to my");
  });

  it("shows a captions failure in the bottom bar while another tab is open", async () => {
    fakeBackend([SPEECH], {
      captionJobs: [CAPTIONS_IDLE, {
        ...CAPTIONS_IDLE, state: "failed", message: "Finding the words didn't work. Please try again.",
      }],
    });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await openTab("Music"); // the user looks elsewhere while it works
    expect(await screen.findByRole("alert", {}, { timeout: 3000 })).toHaveTextContent(
      "Finding the words didn't work"
    );
    expect(screen.getByRole("tab", { name: /^Captions/ })).toHaveTextContent("Captions!");
  });

  it("warns in the bottom bar that captions will be left out after the clips change", async () => {
    const TWO_FOUND = {
      ...FOUND, clips: [SPEECH.id, CLIP.id], pieces: [whole(SPEECH), whole(CLIP)], transitions: ["fade"],
    };
    fakeBackend([SPEECH, CLIP], { captionJobs: [CAPTIONS_IDLE, TWO_FOUND] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await screen.findByLabelText("Caption 1", {}, { timeout: 3000 });
    await openTab("Transition");
    await userEvent.selectOptions(screen.getByLabelText("Between clips"), "dissolve");
    expect(screen.getByRole("alert")).toHaveTextContent("Captions will be left out");
  });

  it("can't make the video or delete files while listening", async () => {
    fakeBackend([SPEECH], { captionJobs: [CAPTIONS_IDLE, LISTENING, LISTENING, LISTENING] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    expect(screen.getByRole("button", { name: "Make video" })).toBeDisabled();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Delete talk.mp4" })).toBeDisabled()
    );
  });
});

describe("music", () => {
  function sentPlan(fetchMock: ReturnType<typeof vi.fn>) {
    const call = fetchMock.mock.calls.find(
      ([url, init]) => url === "/api/video" && (init as RequestInit)?.method === "POST"
    )!;
    return JSON.parse((call[1] as RequestInit).body as string);
  }

  it("explains how to add music when no music file is uploaded", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await openTab("Music");
    expect(await screen.findByText(/Upload a music file/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Song")).not.toBeInTheDocument();
  });

  it("has no music unless the user picks a song", async () => {
    const { fetchMock } = fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);
    await openTab("Music");
    expect(await screen.findByLabelText("Song")).toHaveValue("");
    expect(screen.queryByLabelText("Music volume")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentPlan(fetchMock).music).toBeUndefined();
  });

  it("sends the chosen song and volume (Medium unless changed)", async () => {
    const { fetchMock } = fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);
    await openTab("Music");
    await userEvent.selectOptions(await screen.findByLabelText("Song"), "song.mp3");
    const volume = screen.getByLabelText("Music volume");
    expect(volume).toHaveValue("medium");
    expect(within(volume).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Quiet", "Medium", "Loud",
    ]);
    await userEvent.selectOptions(volume, "loud");
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentPlan(fetchMock).music).toEqual({ id: "bbbbbbbbbbbb", volume: "loud" });
  });

  it("doesn't send a song that was deleted after choosing it", async () => {
    const { fetchMock } = fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);
    await openTab("Music");
    await userEvent.selectOptions(await screen.findByLabelText("Song"), "song.mp3");
    await userEvent.click(screen.getByRole("button", { name: "Delete song.mp3" }));
    await waitFor(() => expect(screen.queryByText("song.mp3")).not.toBeInTheDocument());
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentPlan(fetchMock).music).toBeUndefined();
  });
});

describe("uploads half", () => {
  it("lists uploaded files with length, size and total", async () => {
    fakeBackend([CLIP, SONG]);
    render(<UploadPanel />);

    expect(await screen.findByText("beach.mp4")).toBeInTheDocument();
    expect(screen.getByText("Video, 0:12, 2.3 MB")).toBeInTheDocument();
    expect(screen.getByText("Music, 1:35, 2.9 MB")).toBeInTheDocument();
    expect(screen.getByText("0:12 of 1:30 used")).toBeInTheDocument(); // music not counted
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
    expect(await screen.findByText("Picture, 0:03, 2.3 MB")).toBeInTheDocument();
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

  it("moves a clip down, skipping music, and keeps the new order", async () => {
    const { fetchMock } = fakeBackend([CLIP, SONG, { ...CLIP, id: "eeeeeeeeeeee", name: "second.mp4" }]);
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Move beach.mp4 down" }));

    await waitFor(() => {
      // Only the names in the file list (the music menu also shows song names).
      const names = Array.from(document.querySelectorAll(".file-list .file-name")).map(
        (el) => el.textContent
      );
      // Clips in their new order; music is always listed last, on its own.
      expect(names).toEqual(["second.mp4", "beach.mp4", "song.mp3"]);
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/uploads/order",
      expect.objectContaining({ method: "PUT" })
    );
  });

  it("can't move the first clip up or the last clip down, and music has no arrows", async () => {
    fakeBackend([CLIP, { ...CLIP, id: "eeeeeeeeeeee", name: "second.mp4" }, SONG]);
    render(<UploadPanel />);
    expect(await screen.findByRole("button", { name: "Move beach.mp4 up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move second.mp4 down" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Move song.mp3 up" })).not.toBeInTheDocument();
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

describe("watching and saving the video", () => {
  const NAME = "video-20261206-120000.mp4";
  const DONE: Job = { state: "done", progress: 1, video: NAME, message: null };

  // Make a video and wait for the player to open by itself.
  async function makeAndWatch() {
    fakeBackend([CLIP], { jobs: [IDLE, { ...IDLE, state: "running" }, DONE] });
    render(<UploadPanel />);
    await userEvent.click(await screen.findByRole("button", { name: "Make video" }));
    return screen.findByRole("dialog", { name: "Your video" }, { timeout: 3000 });
  }

  it("plays the video in the tall player, with a Save button that downloads it", async () => {
    const player = await makeAndWatch();
    const video = player.querySelector("video")!;
    expect(video).toHaveAttribute("src", `/api/videos/${NAME}`);
    expect(video).toHaveAttribute("controls");
    expect(video).not.toHaveAttribute("autoplay"); // the user presses play
    const save = within(player).getByRole("link", { name: "Save video" });
    expect(save).toHaveAttribute("href", `/api/videos/${NAME}?download=1`);
    expect(save).toHaveAttribute("download", NAME);
    expect(save).toHaveFocus(); // focus goes into the window
    expect(document.body.style.overflow).toBe("hidden"); // the page behind doesn't scroll
  });

  it("closes with Close, and Watch video opens it again", async () => {
    await makeAndWatch();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(document.body.style.overflow).toBe("");
    await userEvent.click(screen.getByRole("button", { name: "Watch video" }));
    expect(screen.getByRole("dialog", { name: "Your video" })).toBeInTheDocument();
  });

  it("closes with Esc", async () => {
    await makeAndWatch();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes with a click outside the window, but not inside it", async () => {
    const player = await makeAndWatch();
    fireEvent.mouseDown(player);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.mouseDown(player.parentElement!);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("Esc still closes it after a click on an empty part of the window", async () => {
    const player = await makeAndWatch();
    await userEvent.click(player); // the padding, not a button
    expect(player).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps Tab inside the window", async () => {
    const player = await makeAndWatch();
    const video = player.querySelector("video")!;
    const close = within(player).getByRole("button", { name: "Close" });
    close.focus();
    await userEvent.tab();
    expect(video).toHaveFocus();
    await userEvent.tab({ shift: true });
    expect(close).toHaveFocus();
  });

  it("says so if the video can't be loaded", async () => {
    const player = await makeAndWatch();
    fireEvent.error(player.querySelector("video")!);
    expect(within(player).getByRole("alert")).toHaveTextContent("couldn't be loaded");
    expect(within(player).getByRole("button", { name: "Close" })).toBeInTheDocument();
  });

  it("opens the player for a video the chat made too", async () => {
    fakeBackend([CLIP], {
      jobs: [IDLE, DONE],
      chat: [chatReply({ reply: "Making it now.", action: "make_video" })],
    });
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("beach.mp4");
    await userEvent.type(screen.getByLabelText("Message"), "make it");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("dialog", { name: "Your video" }, { timeout: 3000 })).toBeInTheDocument();
  });
});

describe("the chat sees your clips", () => {
  const SEEN: UploadedFile = {
    ...CLIP, summary_state: "done", summary: "A dog runs on a sunny beach and jumps into the sea.",
  };
  const PICTURE: UploadedFile = {
    ...CLIP, id: "cccccccccccc", name: "cake.png", kind: "picture", seconds: 3,
    summary_state: "waiting",
  };

  it("shows what the chat saw in each clip, and nothing for music", async () => {
    fakeBackend([SEEN, PICTURE, { ...SONG, summary_state: null }]);
    render(<UploadPanel />);
    const seen = await screen.findByText(/^Seen: A dog runs/);
    expect(seen).toHaveAttribute("title", SEEN.summary);
    expect(screen.getByText("Waiting for the chat to look at it…")).toBeInTheDocument();
    const songRow = screen.getByText("song.mp3").closest("li")!;
    expect(songRow.querySelector(".file-look")).toBeNull();
  });

  it("tells screen readers when a clip's line changes", async () => {
    fakeBackend([SEEN]);
    render(<UploadPanel />);
    const line = await screen.findByText(/^Seen: A dog runs/);
    expect(line.closest('[role="status"]')).not.toBeNull();
  });

  it("says while it is looking, with the first-time download note", async () => {
    fakeBackend([{ ...CLIP, summary_state: "watching" }], {
      watchMessage: "Downloading the speech model (about 145 MB). This happens only the first time, please wait…",
    });
    render(<UploadPanel />);
    expect(
      await screen.findByText(/^The chat is looking at it… Downloading the speech model/)
    ).toBeInTheDocument();
  });

  it("checks once a second until the clip has been looked at", { timeout: 10000 }, async () => {
    const { files, fetchMock } = fakeBackend([{ ...CLIP, summary_state: "watching" }]);
    render(<UploadPanel />);
    await screen.findByText("The chat is looking at it…");
    Object.assign(files[0], { summary_state: "done", summary: "A beach at sunset." });
    expect(await screen.findByText("Seen: A beach at sunset.", {}, { timeout: 5000 })).toBeInTheDocument();
    // Once nothing is being looked at, it stops asking.
    await new Promise((resolve) => setTimeout(resolve, 200)); // let the page settle first
    const asked = fetchMock.mock.calls.filter(([url]) => url === "/api/uploads").length;
    await new Promise((resolve) => setTimeout(resolve, 1500));
    expect(fetchMock.mock.calls.filter(([url]) => url === "/api/uploads").length).toBe(asked);
  });

  it("shows a failure plainly, and Try again looks at the clip again", async () => {
    const { fetchMock } = fakeBackend([
      { ...CLIP, summary_state: "failed", summary_message: "Could not reach Claude. Please check your internet connection." },
    ]);
    render(<UploadPanel />);
    expect(await screen.findByText(/Could not reach Claude/)).toHaveClass("error");
    await userEvent.click(screen.getByRole("button", { name: "Try again with beach.mp4" }));
    expect(await screen.findByText("Waiting for the chat to look at it…")).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url, init]) => url === `/api/uploads/${CLIP.id}/summary` && init?.method === "POST")
    ).toBe(true);
    expect(screen.queryByRole("button", { name: /Try again/ })).toBeNull();
  });

  it("says plainly on the chat what leaves the PC", () => {
    render(<ChatPanel current={{ transition: "fade", pieces: null, texts: [], music: null, caption_style: "clean", quality: "best", captions_ready: false }} onReply={() => {}} />);
    expect(screen.getByText(/still pictures from them to Claude \(Anthropic\)/)).toBeInTheDocument();
    expect(screen.getByText(/The sound stays on your PC/)).toBeInTheDocument();
    expect(screen.getByText(/ask me what's in them/)).toBeInTheDocument();
  });
});

describe("cut clips into pieces", () => {
  const SUNSET: UploadedFile = { ...CLIP, id: "dddddddddddd", name: "sunset.png", kind: "picture", seconds: 3 };

  function posted(fetchMock: ReturnType<typeof vi.fn>, address: string) {
    const all = fetchMock.mock.calls.filter(
      ([url, init]) => url === address && (init as RequestInit)?.method === "POST"
    );
    return all.map(([, init]) => JSON.parse((init as RequestInit).body as string));
  }

  async function renderPage() {
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("beach.mp4");
  }

  async function say(text: string) {
    await userEvent.type(screen.getByLabelText("Message"), text);
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
  }

  it("shows each whole clip as a piece until something is cut", async () => {
    fakeBackend([CLIP, SUNSET]);
    render(<UploadPanel />);
    await openTab("Pieces");
    expect(screen.getByText("1. beach.mp4")).toBeInTheDocument();
    expect(screen.getByText("2. sunset.png")).toBeInTheDocument();
    expect(screen.getByLabelText("Piece 1 ends at (seconds in the clip)")).toHaveValue(12.4);
    expect(screen.getByLabelText("Speed of piece 2")).toBeDisabled(); // a picture
    expect(screen.queryByRole("button", { name: "Use whole clips" })).toBeNull();
    expect(screen.getByRole("tab", { name: /^Pieces/ })).toHaveTextContent(/^Pieces$/);
  });

  it("trims, slows down and reuses a clip, then makes the video from the pieces", async () => {
    const { fetchMock } = fakeBackend([CLIP, SUNSET]);
    const { container } = render(<UploadPanel />);
    await openTab("Pieces");
    const from = screen.getByLabelText("Piece 1 starts at (seconds in the clip)");
    await userEvent.clear(from);
    await userEvent.type(from, "2.4");
    await userEvent.selectOptions(screen.getByLabelText("Speed of piece 1"), "2");
    expect(screen.getByLabelText("Piece 1 lasts")).toHaveTextContent("0:05"); // 10 s at 2x
    // Reuse the beach clip at the end, slowed down.
    await userEvent.selectOptions(screen.getByLabelText("Clip for a new piece"), CLIP.id);
    await userEvent.click(screen.getByRole("button", { name: "+ Add piece" }));
    const to = screen.getByLabelText("Piece 3 ends at (seconds in the clip)");
    await userEvent.clear(to);
    await userEvent.type(to, "1");
    await userEvent.selectOptions(screen.getByLabelText("Speed of piece 3"), "0.5");

    expect(screen.getByRole("tab", { name: /^Pieces/ })).toHaveTextContent("Pieces3");
    expect(container.querySelectorAll(".timeline-block")).toHaveLength(3);
    // 5 + 3 + 2 s, minus two half-second fades.
    expect(screen.getByText("Video length").parentElement).toHaveTextContent("0:09");
    // The file list's arrows are off: the order is set in the Pieces tab now.
    expect(screen.getByRole("button", { name: "Move beach.mp4 down" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(posted(fetchMock, "/api/video")[0]).toMatchObject({
      pieces: [
        { clip: CLIP.id, start: 2.4, end: 12.4, speed: 2 },
        whole(SUNSET),
        { clip: CLIP.id, start: 0, end: 1, speed: 0.5 },
      ],
      transitions: ["fade", "fade"],
    });
  });

  it("moves and removes pieces, and goes back to whole clips", async () => {
    const { fetchMock } = fakeBackend([CLIP, SUNSET]);
    render(<UploadPanel />);
    await openTab("Pieces");
    await userEvent.click(screen.getByRole("button", { name: "Move piece 2 up" }));
    expect(screen.getByText("1. sunset.png")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove piece 2" }));
    expect(screen.queryByText(/beach\.mp4$/, { selector: ".piece-name" })).toBeNull();
    expect(screen.getByRole("button", { name: "Remove piece 1" })).toBeDisabled(); // the last one stays

    await userEvent.click(screen.getByRole("button", { name: "Use whole clips" }));
    expect(screen.getByText("1. beach.mp4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move beach.mp4 down" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(posted(fetchMock, "/api/video")[0].pieces).toEqual([whole(CLIP), whole(SUNSET)]);
  });

  it("explains a time that isn't a number; empty times mean the clip's start and end", () => {
    const row = { key: "x", clip: CLIP.id, from: "", to: "", speed: 2, fit: "fill", keep: "left" };
    expect(toPieces([row], [CLIP])).toEqual([{ clip: CLIP.id, start: 0, end: 12.4, speed: 2, fit: "fill", keep: "left" }]);
    const bad = { ...row, to: "1e999" };
    expect(() => toPieces([row, bad], [CLIP])).toThrow("Piece 2: times must be seconds");
    expect(usablePieces([row, bad, { ...row, from: "5", to: "4" }], [CLIP])).toHaveLength(1);
    // A picture is never sped up.
    expect(toPieces([{ ...row, clip: SUNSET.id }], [SUNSET])[0].speed).toBe(1);
  });

  it("shows when a piece makes no sense (end before start)", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await openTab("Pieces");
    const to = screen.getByLabelText("Piece 1 ends at (seconds in the clip)");
    await userEvent.clear(to);
    await userEvent.type(to, "0");
    expect(screen.getByLabelText("Piece 1 lasts")).toHaveTextContent("–");
  });

  it("drops the pieces of a deleted clip", async () => {
    fakeBackend([CLIP, SUNSET]);
    render(<UploadPanel />);
    await openTab("Pieces");
    await userEvent.click(screen.getByRole("button", { name: "Move piece 2 up" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete beach.mp4" }));
    await waitFor(() => expect(screen.queryByText("2. beach.mp4")).toBeNull());
    expect(screen.getByText("1. sunset.png")).toBeInTheDocument();
  });

  it("the chat cuts: its pieces are shown and the video is made from them", async () => {
    const { fetchMock } = fakeBackend([CLIP, SUNSET], {
      chat: [
        chatReply({
          reply: "Cut the first 2 seconds and slowed the end. Making it now.",
          edit: {
            clip_order: null, transition: null, texts: null, music: null,
            remove_music: false, caption_style: null,
            pieces: [
              { clip: CLIP.id, start: 2, end: 12.4, speed: 1 },
              { clip: CLIP.id, start: 10, end: 12.4, speed: 0.5 },
            ],
          },
          action: "make_video",
        }),
        chatReply({
          edit: {
            clip_order: null, transition: null, texts: null, music: null,
            remove_music: false, caption_style: null, pieces: [],
          },
          action: "none",
        }),
      ],
    });
    await renderPage();
    await say("cut the first 2 seconds and end in slow motion");
    await waitFor(() => expect(posted(fetchMock, "/api/video")).toHaveLength(1));
    expect(posted(fetchMock, "/api/video")[0].pieces).toEqual([
      { clip: CLIP.id, start: 2, end: 12.4, speed: 1, ...FITS },
      { clip: CLIP.id, start: 10, end: 12.4, speed: 0.5, ...FITS },
    ]);
    await openTab("Pieces");
    expect(screen.getByLabelText("Piece 2 starts at (seconds in the clip)")).toHaveValue(10);
    expect(screen.getByLabelText("Speed of piece 2")).toHaveValue("0.5");

    // The chat is told about the cut, and can go back to whole clips ([]).
    await say("use the whole clips again");
    await waitFor(() => expect(posted(fetchMock, "/api/chat")).toHaveLength(2));
    expect(posted(fetchMock, "/api/chat")[1].current.pieces).toEqual([
      { clip: CLIP.id, start: 2, end: 12.4, speed: 1, ...FITS },
      { clip: CLIP.id, start: 10, end: 12.4, speed: 0.5, ...FITS },
    ]);
    expect(await screen.findByText("2. sunset.png")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use whole clips" })).toBeNull();
  });

  it("captions found before a cut are set aside until the words are found again", async () => {
    const found: CaptionJobAnswer = {
      state: "done", progress: 1, message: null, language: "en",
      captions: [{ text: "Hello everyone.", start: 0, end: 1.4 }],
      clips: [CLIP.id], pieces: [whole(CLIP)], transitions: [],
    };
    fakeBackend([CLIP], { captionJobs: [CAPTIONS_IDLE, found] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await screen.findByLabelText("Caption 1", {}, { timeout: 3000 });
    await openTab("Pieces");
    const from = screen.getByLabelText("Piece 1 starts at (seconds in the clip)");
    await userEvent.clear(from);
    await userEvent.type(from, "3");
    expect(screen.getByRole("alert")).toHaveTextContent("Captions will be left out");
  });
});

describe("cut clips: review fixes", () => {
  const ODD: UploadedFile = { ...CLIP, id: "999999999999", name: "odd.mp4", seconds: 12.345678 };

  it("captions found after a chat cut still fit, even when the clip's length isn't round", async () => {
    const cut = [{ clip: ODD.id, start: 3, end: 12.345678, speed: 1 }];
    const found: CaptionJobAnswer = {
      state: "done", progress: 1, message: null, language: "en",
      captions: [{ text: "Hello everyone.", start: 0, end: 1.4 }],
      clips: [ODD.id], pieces: cut, transitions: [], // as the backend gives them back
    };
    fakeBackend([ODD], {
      chat: [chatReply({
        edit: {
          clip_order: null, transition: null, texts: null, music: null,
          remove_music: false, caption_style: null, pieces: cut,
        },
        action: "find_captions",
      })],
      captionJobs: [CAPTIONS_IDLE, found],
    });
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("odd.mp4");
    await userEvent.type(screen.getByLabelText("Message"), "cut the first 3 seconds and add captions");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByLabelText("Caption 1", {}, { timeout: 4000 })).toHaveValue("Hello everyone.");
    expect(screen.queryByText(/Your clips changed/)).toBeNull();
  });

  it("the strip above the files shows the cut video's length", async () => {
    fakeBackend([CLIP]);
    render(<UploadPanel />);
    await openTab("Pieces");
    const from = screen.getByLabelText("Piece 1 starts at (seconds in the clip)");
    await userEvent.clear(from);
    await userEvent.type(from, "4");
    expect(screen.getByText(/of 1:30 used/)).toHaveTextContent("Cut video 0:08 · 0:12 of 1:30 used");
    await userEvent.click(screen.getByRole("button", { name: "Use whole clips" }));
    expect(screen.getByText(/of 1:30 used/)).toHaveTextContent(/^0:12 of 1:30 used$/);
  });

  it("tells the chat when the user goes back to whole clips", async () => {
    const { fetchMock } = fakeBackend([CLIP], { chat: [chatReply(), chatReply()] });
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("beach.mp4");
    await openTab("Pieces");
    await userEvent.click(screen.getByRole("button", { name: "+ Add piece" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove piece 2" }));
    // The cut now looks just like the whole clip; going back must still be told.
    await userEvent.click(screen.getByRole("button", { name: "Use whole clips" }));
    await userEvent.type(screen.getByLabelText("Message"), "hi");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.filter(([url]) => url === "/api/chat")).toHaveLength(1)
    );
    const [, init] = fetchMock.mock.calls.find(([url]) => url === "/api/chat")!;
    expect(JSON.parse((init as RequestInit).body as string).current.pieces).toBeNull();
  });
});

describe("fit or fill, and the file size", () => {
  const SECOND: UploadedFile = { ...CLIP, id: "cccccccccccc", name: "sunset.png", kind: "picture", seconds: 3 };

  function sentTo(fetchMock: ReturnType<typeof vi.fn>, address: string) {
    return fetchMock.mock.calls
      .filter(([url, init]) => url === address && (init as RequestInit)?.method === "POST")
      .map(([, init]) => JSON.parse((init as RequestInit).body as string));
  }

  it("each piece fits at first; fill shows which part to keep, and both are sent", async () => {
    const { fetchMock } = fakeBackend([CLIP, SECOND]);
    render(<UploadPanel />);
    await openTab("Pieces");
    expect(screen.getByLabelText("How piece 1 fills the screen")).toHaveValue("fit");
    expect(screen.queryByLabelText("Part of piece 1 kept in view")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("How piece 1 fills the screen"), "fill");
    expect(screen.getByLabelText("Part of piece 1 kept in view")).toHaveValue("centre");
    await userEvent.selectOptions(screen.getByLabelText("Part of piece 1 kept in view"), "right");
    expect(screen.queryByLabelText("Part of piece 2 kept in view")).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentTo(fetchMock, "/api/video")[0].pieces).toEqual([
      { ...whole(CLIP), fit: "fill", keep: "right" },
      { ...whole(SECOND), ...FITS },
    ]);
  });

  it("the file size is in the bottom bar, Best at first, and is sent with the video", async () => {
    const { fetchMock } = fakeBackend([CLIP]);
    render(<UploadPanel />);
    const size = await screen.findByLabelText("File size");
    expect(size).toHaveValue("best");
    expect(Array.from((size as HTMLSelectElement).options).map((o) => o.text)).toEqual([
      "Best", "Smaller", "Smallest",
    ]);
    await userEvent.selectOptions(size, "smaller");
    await openTab("Music"); // still there whatever tab is open
    expect(screen.getByLabelText("File size")).toHaveValue("smaller");
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentTo(fetchMock, "/api/video")[0].quality).toBe("smaller");
  });

  it("captions still fit after a piece is set to fill (the sound is the same)", async () => {
    const found: CaptionJobAnswer = {
      state: "done", progress: 1, message: null, language: "en",
      captions: [{ text: "Hello everyone.", start: 0, end: 1.4 }],
      clips: [CLIP.id], pieces: [{ ...whole(CLIP), ...FITS }], transitions: [],
    };
    const { fetchMock } = fakeBackend([CLIP], { captionJobs: [CAPTIONS_IDLE, found] });
    render(<UploadPanel />);
    await openTab("Captions");
    await userEvent.click(await screen.findByRole("button", { name: "Find the words" }));
    await screen.findByLabelText("Caption 1", {}, { timeout: 3000 });
    await openTab("Pieces");
    await userEvent.selectOptions(screen.getByLabelText("How piece 1 fills the screen"), "fill");
    expect(screen.queryByRole("alert")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Make video" }));
    expect(sentTo(fetchMock, "/api/video")[0].captions.lines).toHaveLength(1);
  });

  it("shows the chat's fill and file size, and tells the chat how pieces look", async () => {
    const filled = [{ ...whole(CLIP), fit: "fill", keep: "left" }];
    const { fetchMock } = fakeBackend([CLIP], {
      chat: [
        chatReply({
          edit: {
            clip_order: null, transition: null, texts: null, music: null,
            remove_music: false, caption_style: null, pieces: filled, quality: "smallest",
          },
          action: "none",
        }),
        chatReply(),
      ],
    });
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("beach.mp4");
    await userEvent.type(screen.getByLabelText("Message"), "fill the screen, keep me in view");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(screen.getByLabelText("File size")).toHaveValue("smallest"));
    await openTab("Pieces");
    expect(screen.getByLabelText("How piece 1 fills the screen")).toHaveValue("fill");
    expect(screen.getByLabelText("Part of piece 1 kept in view")).toHaveValue("left");

    await userEvent.type(screen.getByLabelText("Message"), "thanks");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(sentTo(fetchMock, "/api/chat")).toHaveLength(2));
    const current = sentTo(fetchMock, "/api/chat")[1].current;
    expect(current.quality).toBe("smallest");
    expect(current.pieces).toEqual(filled);
  });
});

describe("the app was updated while the page was open", () => {
  it("asks to reload when the backend's version changes, not before", async () => {
    forgetAppVersion();
    fakeBackend([CLIP], { chat: [chatReply()] });
    const pretend = globalThis.fetch;
    let version = "build-1";
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      const response = await pretend(url, init);
      response.headers.set("X-App-Version", version);
      return response;
    });
    render(<MainScreen keyHint="…abcd" onChangeKey={() => {}} />);
    await screen.findByText("beach.mp4");
    expect(screen.queryByText(/The app was updated/)).toBeNull();

    version = "build-2"; // the app was updated and restarted
    await userEvent.type(screen.getByLabelText("Message"), "hi");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/The app was updated. Please reload this page/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
    forgetAppVersion();
  });
});
