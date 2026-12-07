"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import {
  clipsKey,
  findCaptions,
  getCaptionJob,
  getVideoJob,
  isListening,
  startVideo,
  type CaptionJob,
  type ChatOrder,
  type ChatSettings,
  type ClipPlan,
  type TextItem,
  type UploadList,
  type UploadedFile,
  type VideoJob,
} from "@/lib/api";
import { formatDuration, videoSeconds } from "@/lib/format";
import { usePolling } from "@/lib/usePolling";
import CaptionsEditor, { toCaptionRows, type CaptionRow } from "./CaptionsEditor";
import MusicPicker from "./MusicPicker";
import TextItemsEditor, { newTextRow, toTextItems, type TextRow } from "./TextItemsEditor";
import VideoPlayer from "./VideoPlayer";

// The video settings in tabs (text, captions, music, transition) and a bar that
// always shows the video's length and the Make video button. Joins the clips
// and pictures in list order. The chat fills in the same settings (order), and
// is told what they are now (onSettingsChange).

// Friendly names for the styles the backend offers: in the menu, and short on
// the tab (keep in step with TRANSITIONS in backend/app/render.py; a new one
// shows its raw name).
const TRANSITION_NAMES: Record<string, { label: string; short: string }> = {
  none: { label: "No transition (straight cut)", short: "Cut" },
  fade: { label: "Fade", short: "Fade" },
  dissolve: { label: "Dissolve", short: "Dissolve" },
  slideleft: { label: "Slide left", short: "Slide" },
  wipeleft: { label: "Wipe left", short: "Wipe" },
};

const TABS = [
  { id: "text", name: "Text" },
  { id: "captions", name: "Captions" },
  { id: "music", name: "Music" },
  { id: "transition", name: "Transition" },
] as const;
type Tab = (typeof TABS)[number]["id"];

const CAPTIONS_LEFT_OUT =
  "Captions will be left out because your clips changed. Open Captions and find the words again.";

type Props = {
  clips: UploadedFile[]; // clips and pictures, in order (no music)
  settings: UploadList; // the backend's transitions, text styles and limits
  onBusyChange: (busy: boolean) => void;
  order?: ChatOrder | null; // the chat's latest order, already in the new clip order
  onSettingsChange?: (settings: ChatSettings) => void;
};

// The settings a video is made from (besides the clips and captions).
type Choice = {
  transition: string;
  textRows: TextRow[];
  songId: string;
  musicLevel: string;
  captionStyle: string;
};

/** Text rows the user can see and change, from the chat's text items. */
function textRowsFrom(items: TextItem[]): TextRow[] {
  return items.map((item) => ({
    ...newTextRow(item.style),
    text: item.text,
    from: String(item.start),
    to: item.end === null ? "" : String(item.end),
  }));
}

/** The text items for the chat; a row with impossible times is left out. */
function textsForChat(rows: TextRow[]): TextItem[] {
  return rows.flatMap((row) => {
    try {
      return toTextItems([row]);
    } catch {
      return [];
    }
  });
}

export default function MakeVideoBar({
  clips, settings, onBusyChange, order = null, onSettingsChange,
}: Props) {
  const [tab, setTab] = useState<Tab>("text");
  const [transition, setTransition] = useState("fade");
  const [textRows, setTextRows] = useState<TextRow[]>([]);
  const [job, setJob] = useState<VideoJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [captionJob, setCaptionJob] = useState<CaptionJob | null>(null);
  const [captionRows, setCaptionRows] = useState<CaptionRow[]>([]);
  const [captionStyle, setCaptionStyle] = useState("clean");
  const [chosenSong, setChosenSong] = useState("");
  const [musicLevel, setMusicLevel] = useState(settings.default_music_level);
  const [playerOpen, setPlayerOpen] = useState(false);
  const tabRefs = useRef<Partial<Record<Tab, HTMLButtonElement | null>>>({});

  const songs = settings.files.filter((f) => f.kind === "music");
  // If the chosen song was deleted, there is no music.
  const songId = songs.some((s) => s.id === chosenSong) ? chosenSong : "";

  const running = job?.state === "running";
  const finished = job?.state === "done" ? job.video : null; // the newest video's name
  const listening = isListening(captionJob);
  const planWith = (style: string): ClipPlan => ({
    clips: clips.map((c) => c.id),
    transitions: Array(Math.max(0, clips.length - 1)).fill(style),
  });
  const plan = planWith(transition);
  // Captions only fit the clips and transitions they were found for.
  const captionsFit = (clipPlan: ClipPlan) =>
    captionJob === null || clipsKey(captionJob) === clipsKey(clipPlan);
  const captionsStale = captionRows.length > 0 && !captionsFit(plan);
  const captionsReady = captionRows.length > 0 && !captionsStale;
  // Shown in whole seconds cut down (19.6 s -> 0:19), the way video players show it.
  const length = videoSeconds(
    clips.map((c) => c.seconds),
    transition,
    settings.transition_seconds
  );

  // After a page refresh, pick up work still in progress, and the newest
  // finished video (offered with Watch video, not opened by itself).
  // Older caption results are not shown again: the clips may have changed since.
  useEffect(() => {
    getVideoJob()
      .then((j) => (j.state === "running" || j.state === "done") && setJob(j))
      .catch((e: Error) => setError(e.message));
    getCaptionJob()
      .then((j) => isListening(j) && setCaptionJob(j))
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    onBusyChange(running || listening);
  }, [running, listening, onBusyChange]);

  const onVideoAnswer = useCallback((j: VideoJob) => {
    setJob(j);
    setError(null); // the backend answered, so an older error no longer applies
    // Only asked while a video is being made, so this is the moment it finished.
    if (j.state === "done" && j.video) setPlayerOpen(true);
  }, []);
  const onCaptionAnswer = useCallback((j: CaptionJob) => {
    setCaptionJob(j);
    setError(null);
    if (j.state === "done") setCaptionRows(toCaptionRows(j.captions));
  }, []);
  usePolling(running, getVideoJob, onVideoAnswer, setError);
  usePolling(listening, getCaptionJob, onCaptionAnswer, setError);

  async function findWords(clipPlan = plan) {
    setError(null);
    try {
      const started = await findCaptions(clipPlan);
      setCaptionRows([]); // only now: a refused search keeps the user's corrections
      setCaptionJob(started);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  // Uses the settings on screen, or the ones the chat just chose (they are not
  // on screen until the next render).
  async function make(choice: Choice = { transition, textRows, songId, musicLevel, captionStyle }) {
    setError(null);
    setPlayerOpen(false); // a new video replaces the one shown
    try {
      const clipPlan = planWith(choice.transition);
      const captions =
        captionRows.length && captionsFit(clipPlan)
          ? {
              style: choice.captionStyle,
              lines: captionRows.map(({ text, start, end }) => ({ text, start, end })),
            }
          : undefined;
      const music = choice.songId ? { id: choice.songId, volume: choice.musicLevel } : undefined;
      setJob(await startVideo({ ...clipPlan, texts: toTextItems(choice.textRows), captions, music }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  // Tell the chat what the settings are now.
  useEffect(() => {
    onSettingsChange?.({
      transition,
      texts: textsForChat(textRows),
      music: songId ? { id: songId, volume: musicLevel } : null,
      caption_style: captionStyle,
      captions_ready: captionsReady,
    });
  }, [transition, textRows, songId, musicLevel, captionStyle, captionsReady, onSettingsChange]);

  // An order from the chat, followed once: show its settings, then make the
  // video or find the words with them.
  const followedOrder = useRef(0);
  useEffect(() => {
    if (!order || order.id === followedOrder.current) return;
    followedOrder.current = order.id;
    const edit = order.edit;
    const choice: Choice = {
      transition: edit?.transition ?? transition,
      textRows: edit?.texts ? textRowsFrom(edit.texts) : textRows,
      songId: edit?.remove_music ? "" : (edit?.music?.id ?? songId),
      musicLevel: edit?.music?.volume ?? musicLevel,
      captionStyle: edit?.caption_style ?? captionStyle,
    };
    const follow = async () => {
      setTransition(choice.transition);
      setTextRows(choice.textRows);
      setChosenSong(choice.songId);
      setMusicLevel(choice.musicLevel);
      setCaptionStyle(choice.captionStyle);
      if (order.action === "find_captions") {
        setTab("captions"); // so the user sees the words appear and can check them
        await findWords(planWith(choice.transition));
      } else if (order.action === "make_video") {
        await make(choice);
      }
    };
    follow();
    // Runs only for a new order; the settings it reads are the ones on screen now.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order]);

  // A captions message the user must see even while another tab is open:
  // no speech, a failure, or captions left out because the clips changed.
  const captionNotice =
    captionJob?.state === "no_speech" || captionJob?.state === "failed"
      ? captionJob.message
      : captionsStale
        ? CAPTIONS_LEFT_OUT
        : null;

  // A small hint on each tab showing what is set there ("!" needs attention).
  const hints: Record<Tab, string | null> = {
    text: textRows.length ? String(textRows.length) : null,
    captions: listening
      ? "…"
      : captionNotice
        ? "!"
        : captionRows.length
          ? String(captionRows.length)
          : null,
    music: songId ? "On" : null,
    transition: TRANSITION_NAMES[transition]?.short ?? transition,
  };

  // Left/right arrow keys move between tabs; Home and End go to the first and last.
  function handleTabKey(event: KeyboardEvent) {
    const at = TABS.findIndex((t) => t.id === tab);
    const moves: Record<string, number> = {
      ArrowRight: (at + 1) % TABS.length,
      ArrowLeft: (at - 1 + TABS.length) % TABS.length,
      Home: 0,
      End: TABS.length - 1,
    };
    if (!(event.key in moves)) return;
    event.preventDefault(); // don't also scroll the tab strip or the page
    const next = TABS[moves[event.key]].id;
    setTab(next);
    tabRefs.current[next]?.focus();
  }

  return (
    <div className="make-video">
      <div className="tabs" role="tablist" aria-label="Video settings" onKeyDown={handleTabKey}>
        {TABS.map(({ id, name }) => (
          <button
            key={id}
            ref={(el) => {
              tabRefs.current[id] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={tab === id}
            aria-controls="settings-panel"
            tabIndex={tab === id ? 0 : -1}
            className={`tab${hints[id] === "!" ? " needs-attention" : ""}`}
            onClick={() => setTab(id)}
          >
            {name}
            {hints[id] && <span className="tab-hint">{hints[id]}</span>}
          </button>
        ))}
      </div>

      {/* One panel for all tabs: it shows the open tab's settings. */}
      <div className="tab-panel" role="tabpanel" id="settings-panel" aria-labelledby={`tab-${tab}`}>
        {tab === "text" && (
          <TextItemsEditor
            rows={textRows}
            onChange={setTextRows}
            styles={settings.text_styles}
            maxChars={settings.max_text_chars}
            maxItems={settings.max_text_items}
            disabled={running}
          />
        )}
        {tab === "captions" && (
          <CaptionsEditor
            job={captionJob}
            rows={captionRows}
            onRowsChange={setCaptionRows}
            style={captionStyle}
            onStyleChange={setCaptionStyle}
            styles={settings.text_styles}
            stale={captionsStale}
            canFind={clips.length > 0}
            onFind={() => findWords()}
            disabled={running}
          />
        )}
        {tab === "music" && (
          <MusicPicker
            songs={songs}
            songId={songId}
            onSongChange={setChosenSong}
            level={musicLevel}
            onLevelChange={setMusicLevel}
            levels={settings.music_levels}
            disabled={running}
          />
        )}
        {tab === "transition" && (
          <div className="field">
            <label htmlFor="transition">Between clips</label>
            <select
              id="transition"
              value={transition}
              onChange={(e) => setTransition(e.target.value)}
              disabled={running}
            >
              {settings.transitions.map((t) => (
                <option key={t} value={t}>
                  {TRANSITION_NAMES[t]?.label ?? t}
                </option>
              ))}
            </select>
            <p className="hint">Each transition takes half a second.</p>
          </div>
        )}
      </div>

      <footer className="make-bar">
        <div className="make-row">
          <p className="video-length">
            <span className="muted">Video length</span>
            <strong>{clips.length ? formatDuration(Math.floor(length)) : "–"}</strong>
          </p>
          <button
            type="button"
            className="button"
            onClick={() => make()}
            disabled={running || listening || clips.length === 0}
          >
            Make video
          </button>
        </div>

        {clips.length === 0 && (
          <p className="hint">Upload a clip or picture to make a video.</p>
        )}
        {running && (
          <div className="make-progress">
            <p className="small">Making your video… {Math.round(job.progress * 100)}%</p>
            <progress value={job.progress} max={1} aria-label="Making your video" />
          </div>
        )}
        {captionNotice && tab !== "captions" && (
          <p className={captionJob?.state === "failed" ? "error small" : "small"} role="alert">
            {captionNotice}
          </p>
        )}
        {finished && (
          <p className="small">
            Your video is ready.{" "}
            <button type="button" className="link-button" onClick={() => setPlayerOpen(true)}>
              Watch video
            </button>
          </p>
        )}
        {playerOpen && finished && <VideoPlayer name={finished} onClose={() => setPlayerOpen(false)} />}
        {(error || job?.state === "failed") && (
          <p className="error small" role="alert">
            {error ?? job?.message}
          </p>
        )}
      </footer>
    </div>
  );
}
