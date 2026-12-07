"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { videoDownloadUrl, videoUrl } from "@/lib/api";

// The finished video in a big window over the page, in the tall Shorts shape,
// with Save video and Close. Esc, Close or a click outside closes it.
// A hand-made dialog (not <dialog>): the test browser (jsdom) can't open a
// native one, and this works the same everywhere.

type Props = {
  name: string; // the video's file name, like video-20261207-153012.mp4
  onClose: () => void;
};

const NOT_LOADED = "This video couldn't be loaded. It may have been deleted. Please make it again.";

export default function VideoPlayer({ name, onClose }: Props) {
  const [failed, setFailed] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);

  // While open: focus goes into the window, the page behind doesn't scroll,
  // and focus goes back where it was when the window closes.
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    cardRef.current?.querySelector<HTMLElement>("a, button")?.focus();
    return () => {
      document.body.style.overflow = overflow;
      before?.focus?.();
    };
  }, []);

  // Esc closes; Tab and Shift+Tab stay inside the window.
  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key !== "Tab" || !cardRef.current) return;
    const items = Array.from(
      cardRef.current.querySelectorAll<HTMLElement>("video[controls], a[href], button")
    );
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  return createPortal(
    // A click on the dim background (not on the window) closes it.
    <div
      className="player-backdrop"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={handleKeyDown}
    >
      {/* tabIndex -1: a click on an empty part of the window keeps the focus
          inside it, so Esc and the Tab trap keep working. */}
      <div
        className="player-card"
        role="dialog"
        aria-modal="true"
        aria-label="Your video"
        tabIndex={-1}
        ref={cardRef}
      >
        {failed ? (
          <p className="error player-problem" role="alert">
            {NOT_LOADED}
          </p>
        ) : (
          <video
            key={name}
            className="player-video"
            src={videoUrl(name)}
            controls
            playsInline
            tabIndex={0} // reachable with Tab in every browser
            onError={() => setFailed(true)}
          />
        )}
        <div className="player-actions">
          <a className="button" href={videoDownloadUrl(name)} download={name}>
            Save video
          </a>
          <button type="button" className="button secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
