"use client";

import { useEffect, useState } from "react";
import { getStatus, type Status } from "@/lib/api";
import KeySetup from "./components/KeySetup";
import MainScreen from "./components/MainScreen";
import Notice from "./components/Notice";

export default function Home() {
  const [status, setStatus] = useState<Status | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [changingKey, setChangingKey] = useState(false);

  useEffect(() => {
    getStatus()
      .then(setStatus)
      .catch((e: Error) => setLoadError(e.message));
  }, []);

  if (loadError) return <Notice title="Can't connect">{loadError}</Notice>;
  if (!status) return <Notice title="Loading…" />;

  if (!status.ffmpeg_found) {
    return <Notice title="FFmpeg is needed">{status.ffmpeg_message}</Notice>;
  }

  if (!status.has_key || changingKey) {
    return (
      <KeySetup
        changing={status.has_key}
        keyHint={status.key_hint}
        onSaved={(newStatus) => {
          setStatus(newStatus);
          setChangingKey(false);
        }}
        onCancel={() => setChangingKey(false)}
        onRemoved={() => {
          setStatus({ ...status, has_key: false, key_hint: null });
          setChangingKey(false);
        }}
      />
    );
  }

  return <MainScreen keyHint={status.key_hint} onChangeKey={() => setChangingKey(true)} />;
}
