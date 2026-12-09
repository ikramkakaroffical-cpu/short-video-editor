"use client";

import { useEffect, useRef, useState } from "react";
import { onAppUpdated, type ChatOrder, type ChatReply, type ChatSettings } from "@/lib/api";
import ChatPanel from "./ChatPanel";
import UploadPanel from "./UploadPanel";

// The main page: chat on the left half, uploads and files on the right half.
// The right half tells the chat what the settings are now; the chat sends the
// right half an order (settings to apply, then what to do).

type Props = {
  keyHint: string | null;
  onChangeKey: () => void;
};

const START_SETTINGS: ChatSettings = {
  transition: "fade",
  pieces: null,
  texts: [],
  music: null,
  caption_style: "clean",
  quality: "best",
  captions_ready: false,
};

export default function MainScreen({ keyHint, onChangeKey }: Props) {
  const [settings, setSettings] = useState<ChatSettings>(START_SETTINGS);
  const [order, setOrder] = useState<ChatOrder | null>(null);
  const nextOrder = useRef(1);
  // The app was updated (and restarted) while this page was open.
  const [updated, setUpdated] = useState(false);
  useEffect(() => onAppUpdated(() => setUpdated(true)), []);

  function followReply(reply: ChatReply) {
    if (!reply.edit && reply.action === "none") return; // just talk
    setOrder({ id: nextOrder.current++, edit: reply.edit, action: reply.action });
  }

  return (
    <div className="app-shell">
      {/* One block for the top bar and any update note: the page is a two-row grid. */}
      <div>
        <header className="top-bar">
          <span className="brand">
            <span className="brand-mark" aria-hidden="true" />
            Short Video Editor
          </span>
          <span className="key-status">
            <span className="muted">Key saved {keyHint}</span>
            <button type="button" className="link-button" onClick={onChangeKey}>
              Change key
            </button>
          </span>
        </header>
        {updated && (
          <p className="update-note" role="alert">
            The app was updated. Please reload this page to use the new version.{" "}
            <button type="button" className="link-button" onClick={() => window.location.reload()}>
              Reload
            </button>
          </p>
        )}
      </div>
      <main className="halves">
        <ChatPanel current={settings} onReply={followReply} />
        <UploadPanel order={order} onSettingsChange={setSettings} />
      </main>
    </div>
  );
}
