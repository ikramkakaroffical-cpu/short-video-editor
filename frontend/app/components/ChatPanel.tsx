"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { sendChat, type ChatReply, type ChatSettings, type ChatTurn } from "@/lib/api";

// The chat half. The user's words go to Claude (through the backend), which
// answers with a reply and the settings to change. The right half applies
// them and makes the video or finds the words (onReply).
// The conversation is kept until the page is refreshed.

type Message = { from: "you" | "app"; text: string; kind?: "note" | "error" };

const WELCOME =
  "Hey there! 👋 I'm your video buddy. Drop your clips, pictures and music on the right, then tell me how you want your video to look. I'll do the editing. I look at each clip too, so you can ask me what's in them.";

// Said plainly on the page: what leaves the PC when the chat looks at clips.
export const PRIVACY_NOTE =
  "To know what's in your clips, the app sends still pictures from them to Claude (Anthropic). The sound stays on your PC: only the words found on your PC are sent.";

// Shown one after another while Claude works on the answer.
const WAITING = [
  "Reading your message…",
  "Looking at your clips…",
  "Working out the best edit…",
  "Almost there…",
];
const WAITING_STEP_MS = 2000;

type Props = {
  current: ChatSettings; // what the settings are now
  onReply: (reply: ChatReply) => void;
};

export default function ChatPanel({ current, onReply }: Props) {
  const [messages, setMessages] = useState<Message[]>([{ from: "app", text: WELCOME }]);
  const [history, setHistory] = useState<ChatTurn[]>([]); // what Claude has seen
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [waitStep, setWaitStep] = useState(0);
  const listRef = useRef<HTMLOListElement>(null);

  // Keep the newest message in view.
  useEffect(() => {
    const list = listRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [messages, sending]);

  // While waiting, move on to the next waiting line every 2 seconds (the last one stays).
  useEffect(() => {
    if (!sending) return;
    const timer = setInterval(
      () => setWaitStep((step) => Math.min(step + 1, WAITING.length - 1)),
      WAITING_STEP_MS
    );
    return () => clearInterval(timer);
  }, [sending]);

  async function send(event?: FormEvent) {
    event?.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;
    setMessages((m) => [...m, { from: "you", text }]);
    setDraft("");
    setWaitStep(0);
    setSending(true);
    const turns: ChatTurn[] = [...history, { role: "user", content: text }];
    try {
      const answer = await sendChat(turns, current);
      const shown: Message[] = [{ from: "app", text: answer.reply }];
      if (answer.note) shown.push({ from: "app", text: answer.note, kind: "note" });
      setMessages((m) => [...m, ...shown]);
      // Claude also sees the note next time, so it knows what didn't happen.
      const said = answer.note ? `${answer.reply}\n(${answer.note})` : answer.reply;
      setHistory([...turns, { role: "assistant", content: said }]);
      onReply(answer);
    } catch (e) {
      // Not added to the history, so the user can simply send it again.
      setMessages((m) => [...m, { from: "app", text: (e as Error).message, kind: "error" }]);
    } finally {
      setSending(false);
    }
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
      <ol className="messages" aria-live="polite" ref={listRef}>
        {messages.map((message, i) => (
          <li
            key={i}
            className={`message from-${message.from}${message.kind ? ` ${message.kind}` : ""}`}
            role={message.kind === "error" ? "alert" : undefined}
          >
            {message.text}
          </li>
        ))}
        {sending && <li className="message from-app thinking">{WAITING[waitStep]}</li>}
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
        <button type="submit" className="button" disabled={!draft.trim() || sending}>
          Send
        </button>
      </form>
      <p className="chat-privacy">{PRIVACY_NOTE}</p>
    </section>
  );
}
