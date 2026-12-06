// The main page: chat on the left half, uploads and files on the right half.
// Both halves are placeholders until their Jira steps are built.

type Props = {
  keyHint: string | null;
  onChangeKey: () => void;
};

export default function MainScreen({ keyHint, onChangeKey }: Props) {
  return (
    <div className="app-shell">
      <header className="top-bar">
        <span className="brand">Short Video Editor</span>
        <span className="muted small">
          Key saved {keyHint}
          <button type="button" className="link-button" onClick={onChangeKey}>
            Change key
          </button>
        </span>
      </header>
      <main className="halves">
        <section className="panel" aria-label="Chat">
          <h2>Chat</h2>
          <p className="muted">Coming soon: tell the AI how you want your video edited.</p>
        </section>
        <section className="panel" aria-label="Your files">
          <h2>Your files</h2>
          <p className="muted">Coming soon: upload your clips, pictures and music here.</p>
        </section>
      </main>
    </div>
  );
}
