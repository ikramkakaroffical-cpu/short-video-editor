import type { UploadedFile } from "@/lib/api";
import { formatDuration } from "@/lib/format";

// A strip showing each clip and picture as a block sized by its length, out of
// the total length allowed. Long and short clips can be told apart at a glance.

type Props = {
  clips: UploadedFile[]; // clips and pictures, in order
  usedSeconds: number;
  maxSeconds: number;
};

export default function Timeline({ clips, usedSeconds, maxSeconds }: Props) {
  return (
    <div className="timeline">
      <div className="timeline-track" aria-hidden="true">
        {clips.map((clip) => (
          <span
            key={clip.id}
            className={`timeline-block ${clip.kind}`}
            style={{ width: `${(clip.seconds / maxSeconds) * 100}%` }}
            title={`${clip.name}, ${formatDuration(clip.seconds)}`}
          />
        ))}
      </div>
      <p className="timeline-caption">
        {formatDuration(usedSeconds)} of {formatDuration(maxSeconds)} used
      </p>
    </div>
  );
}
