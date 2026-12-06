"use client";

import { useState, type FormEvent } from "react";
import { deleteKey, saveKey, type Status } from "@/lib/api";

type Props = {
  changing: boolean; // true when a key is already saved and the user is replacing it
  keyHint: string | null;
  onSaved: (status: Status) => void;
  onCancel: () => void;
  onRemoved: () => void;
};

export default function KeySetup({ changing, keyHint, onSaved, onCancel, onRemoved }: Props) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Runs a backend call while showing "busy"; on failure shows its message.
  // (lib/api.ts always throws an Error with a message that is safe to show.)
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    run(async () => onSaved(await saveKey(key)));
  }

  function handleRemove() {
    run(async () => {
      await deleteKey();
      onRemoved();
    });
  }

  return (
    <main className="center-screen">
      <form className="card" onSubmit={handleSubmit}>
        <h1>{changing ? "Change your Claude API key" : "Welcome to Short Video Editor"}</h1>
        <p className="muted">
          {changing
            ? `A key ending in ${keyHint ?? "…"} is saved. Paste a new one to replace it.`
            : "To start, add your Claude API key. You only need to do this once."}
        </p>

        <label htmlFor="api-key">Claude API key</label>
        <input
          id="api-key"
          type="password"
          autoComplete="off"
          spellCheck={false}
          placeholder="sk-ant-..."
          value={key}
          onChange={(e) => setKey(e.target.value)}
          disabled={busy}
          autoFocus
        />

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="button" disabled={busy}>
          {busy ? "Checking your key…" : "Save key"}
        </button>

        {changing && (
          <div className="row">
            <button type="button" className="link-button" onClick={onCancel} disabled={busy}>
              Cancel
            </button>
            <button type="button" className="link-button" onClick={handleRemove} disabled={busy}>
              Remove saved key
            </button>
          </div>
        )}

        <p className="small muted">
          Don&apos;t have a key? Create one at{" "}
          <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noreferrer">
            console.anthropic.com
          </a>
          . Your key is saved only on this PC, in the app&apos;s data folder.
        </p>
      </form>
    </main>
  );
}
