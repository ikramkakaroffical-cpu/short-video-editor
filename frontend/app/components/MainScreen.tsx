import ChatPanel from "./ChatPanel";
import UploadPanel from "./UploadPanel";

// The main page: chat on the left half, uploads and files on the right half.

type Props = {
  keyHint: string | null;
  onChangeKey: () => void;
};

export default function MainScreen({ keyHint, onChangeKey }: Props) {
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
        <ChatPanel />
        <UploadPanel />
      </main>
    </div>
  );
}
