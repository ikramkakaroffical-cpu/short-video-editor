import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import Home from "@/app/page";
import type { Status } from "@/lib/api";

const NO_KEY: Status = { ffmpeg_found: true, ffmpeg_message: null, has_key: false, key_hint: null };
const HAS_KEY: Status = { ...NO_KEY, has_key: true, key_hint: "…a1B2" };

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

// A pretend backend that behaves like the real FastAPI one.
function fakeBackend(initial: Status, reject?: { status: number; detail: string }) {
  let status = { ...initial };
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/status") return json(status);
    if (url === "/api/uploads") {
      return json({
        files: [],
        clip_seconds: 0,
        max_clip_seconds: 90,
        accepted_extensions: [".mp4"],
        max_upload_bytes: 500 * 1024 * 1024,
        transitions: ["none", "fade"],
        transition_seconds: 0.5,
        text_styles: ["bold", "clean", "highlight"],
        max_text_chars: 80,
        max_text_items: 10,
        music_levels: ["quiet", "medium", "loud"],
      default_music_level: "medium",
      });
    }
    if (url === "/api/video") return json({ state: "idle", progress: 0, video: null, message: null });
    if (url === "/api/captions") {
      return json({ state: "idle", progress: 0, message: null, language: null, captions: [] });
    }
    if (url === "/api/key" && method === "POST") {
      if (reject) return json({ detail: reject.detail }, reject.status);
      const key: string = JSON.parse(init!.body as string).key.trim();
      if (!key) return json({ detail: "Please paste your Claude API key." }, 400);
      status = { ...status, has_key: true, key_hint: "…" + key.slice(-4) };
      return json(status);
    }
    if (url === "/api/key" && method === "DELETE") {
      status = { ...status, has_key: false, key_hint: null };
      return new Response(null, { status: 204 });
    }
    throw new Error(`Unexpected call: ${method} ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("first page (no key saved)", () => {
  it("asks for the key", async () => {
    fakeBackend(NO_KEY);
    render(<Home />);
    expect(await screen.findByText("Welcome to Short Video Editor")).toBeInTheDocument();
    expect(screen.getByLabelText("Claude API key")).toHaveAttribute("type", "password");
    expect(screen.queryByText("Cancel")).not.toBeInTheDocument();
  });

  it("saves a good key and opens the main page", async () => {
    const fetchMock = fakeBackend(NO_KEY);
    render(<Home />);
    await userEvent.type(await screen.findByLabelText("Claude API key"), "sk-ant-test-wxyz");
    await userEvent.click(screen.getByRole("button", { name: "Save key" }));

    expect(await screen.findByLabelText("Chat")).toBeInTheDocument();
    expect(screen.getByLabelText("Your files")).toBeInTheDocument();
    expect(screen.getByText(/Key saved …wxyz/)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/key", expect.objectContaining({ method: "POST" }));
  });

  it("shows the backend's message when the key is rejected, and stays on the key page", async () => {
    fakeBackend(NO_KEY, { status: 400, detail: "This key was not accepted by Anthropic." });
    render(<Home />);
    await userEvent.type(await screen.findByLabelText("Claude API key"), "sk-ant-wrong");
    await userEvent.click(screen.getByRole("button", { name: "Save key" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This key was not accepted by Anthropic."
    );
    expect(screen.getByRole("button", { name: "Save key" })).toBeEnabled();
    expect(screen.queryByLabelText("Chat")).not.toBeInTheDocument();
  });

  it("asks for a key when the box is empty", async () => {
    fakeBackend(NO_KEY);
    render(<Home />);
    await userEvent.click(await screen.findByRole("button", { name: "Save key" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Please paste your Claude API key."
    );
  });

  it("explains in plain words if the app stops while saving", async () => {
    fakeBackend(NO_KEY);
    render(<Home />);
    await userEvent.type(await screen.findByLabelText("Claude API key"), "sk-ant-test");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await userEvent.click(screen.getByRole("button", { name: "Save key" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("backend is not answering");
    expect(alert).not.toHaveTextContent("Failed to fetch");
  });
});

describe("main page (key already saved)", () => {
  it("skips the key page and shows the two halves", async () => {
    fakeBackend(HAS_KEY);
    render(<Home />);
    expect(await screen.findByLabelText("Chat")).toBeInTheDocument();
    expect(screen.getByText(/Key saved …a1B2/)).toBeInTheDocument();
  });

  it("Change key opens the key page, and Cancel goes back", async () => {
    fakeBackend(HAS_KEY);
    render(<Home />);
    await userEvent.click(await screen.findByRole("button", { name: "Change key" }));

    expect(screen.getByText("Change your Claude API key")).toBeInTheDocument();
    expect(screen.getByText(/ending in …a1B2/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByLabelText("Chat")).toBeInTheDocument();
  });

  it("Remove saved key goes back to the first page", async () => {
    fakeBackend(HAS_KEY);
    render(<Home />);
    await userEvent.click(await screen.findByRole("button", { name: "Change key" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove saved key" }));

    expect(await screen.findByText("Welcome to Short Video Editor")).toBeInTheDocument();
  });
});

describe("problems", () => {
  it("tells the user to install FFmpeg when it is missing", async () => {
    fakeBackend({ ...NO_KEY, ffmpeg_found: false, ffmpeg_message: "Please install FFmpeg." });
    render(<Home />);
    expect(await screen.findByText("FFmpeg is needed")).toBeInTheDocument();
    expect(screen.getByText("Please install FFmpeg.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Claude API key")).not.toBeInTheDocument();
  });

  it("explains when the backend is not running", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    render(<Home />);
    expect(await screen.findByText("Can't connect")).toBeInTheDocument();
    expect(screen.getByText(/backend is not answering/)).toBeInTheDocument();
  });
});
