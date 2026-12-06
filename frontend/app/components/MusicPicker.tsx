"use client";

import type { UploadedFile } from "@/lib/api";

// Background music: pick one of the uploaded music files (or none) and how
// loud it is. The music is mixed under the clips' sound, dips while someone
// talks, loops if it is short, and fades out at the end.

// The backend's level names ("quiet", ...) shown with a capital letter.
const label = (level: string) => level.charAt(0).toUpperCase() + level.slice(1);

type Props = {
  songs: UploadedFile[]; // uploaded music files
  songId: string; // "" means no music
  onSongChange: (id: string) => void;
  level: string;
  onLevelChange: (level: string) => void;
  levels: string[];
  disabled: boolean;
};

export default function MusicPicker({
  songs, songId, onSongChange, level, onLevelChange, levels, disabled,
}: Props) {
  return (
    <fieldset className="text-items" disabled={disabled}>
      <legend>Music</legend>
      {songs.length === 0 ? (
        <p className="small muted">
          Upload a music file (MP3, WAV or M4A) to play it under your video.
        </p>
      ) : (
        <div className="row-controls">
          <select aria-label="Music" value={songId} onChange={(e) => onSongChange(e.target.value)}>
            <option value="">No music</option>
            {songs.map((song) => (
              <option key={song.id} value={song.id}>
                {song.name}
              </option>
            ))}
          </select>
          {songId && (
            <select
              aria-label="Music volume"
              value={level}
              onChange={(e) => onLevelChange(e.target.value)}
            >
              {levels.map((l) => (
                <option key={l} value={l}>
                  {label(l)}
                </option>
              ))}
            </select>
          )}
        </div>
      )}
      {songId && (
        <p className="small muted">
          Plays quieter than the voices, dips while someone talks, repeats if it is shorter than
          the video, and fades out at the end.
        </p>
      )}
    </fieldset>
  );
}
