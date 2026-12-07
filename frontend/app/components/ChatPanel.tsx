"use client";

import { useState, type FormEvent, type KeyboardEvent } from "react";

// The chat half. It looks and works like a chat, but is not connected to the
// AI yet: that happens in a later step (Jira NOED-7).

type Message = { from: "you" | "app"; text: string };

const WELCOME =
  "Hi! Upload your clips, pictures and music in Your files. Then tell me how you want your video to look.";
const NOT_YET =
  "Got it. I can't edit videos yet: AI editing arrives in a later step of this app.";

export default function ChatPanel() {
  const [messages, setMessages] = useState<Message[]>([{ from: "app", text: WELCOME }]);
  const [draft, setDraft] = useState("");

  function send(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setMessages((m) => [...m, { from: "you", text }, { from: "app", text: NOT_YET }]);
    setDraft("");
  }

  // Enter sends; Shift+Enter makes a new line.
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  }

  return (
    <section className="panel chat" aria-label="Chat">
      <header className="panel-header">
        <h2>Chat</h2>
      </header>
      <ol className="messages" aria-live="polite">
        {messages.map((message, i) => (
          <li key={i} className={`message from-${message.from}`}>
            {message.text}
          </li>
        ))}
      </ol>
      <form className="chat-form" onSubmit={send}>
        <label htmlFor="chat-input" className="visually-hidden">
          Message
        </label>
        <textarea
          id="chat-input"
          rows={2}
          placeholder="For example: join my clips with fades and add a title"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button type="submit" className="button" disabled={!draft.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
