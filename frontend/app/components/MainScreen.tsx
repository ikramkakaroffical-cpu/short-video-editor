"use client";

import { useRef, useState } from "react";
import type { ChatOrder, ChatReply, ChatSettings } from "@/lib/api";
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
  captions_ready: false,
};

export default function MainScreen({ keyHint, onChangeKey }: Props) {
  const [settings, setSettings] = useState<ChatSettings>(START_SETTINGS);
  const [order, setOrder] = useState<ChatOrder | null>(null);
  const nextOrder = useRef(1);

  function followReply(reply: ChatReply) {
    if (!reply.edit && reply.action === "none") return; // just talk
    setOrder({ id: nextOrder.current++, edit: reply.edit, action: reply.action });
  }

  return (
    <div className="app-shell">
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
      <main className="halves">
        <ChatPanel current={settings} onReply={followReply} />
        <UploadPanel order={order} onSettingsChange={setSettings} />
      </main>
    </div>
  );
}
