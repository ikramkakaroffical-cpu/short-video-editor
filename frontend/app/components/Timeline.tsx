import { pieceSeconds, type Piece, type UploadedFile } from "@/lib/api";
import { formatDuration } from "@/lib/format";

// A strip showing each piece of the video (each whole clip and picture when
// nothing is cut) as a block sized by its length, out of the total length
// allowed. Long and short pieces can be told apart at a glance.

type Props = {
  clips: UploadedFile[]; // clips and pictures, in order
  pieces?: Piece[]; // the pieces the video uses; whole clips if not given
  cutSeconds?: number; // the cut video's length, when the clips are cut
  usedSeconds: number; // clips and pictures uploaded
  maxSeconds: number;
};

export default function Timeline({ clips, pieces, cutSeconds, usedSeconds, maxSeconds }: Props) {
  const blocks = pieces
    ? pieces.flatMap((piece, i) => {
        const clip = clips.find((c) => c.id === piece.clip);
        if (!clip) return [];
        const seconds = pieceSeconds(piece);
        const part = `${formatDuration(piece.start)}–${formatDuration(piece.end)}`;
        return [{ key: `${i}-${piece.clip}`, kind: clip.kind, seconds, title: `${clip.name}, ${part}` }];
      })
    : clips.map((clip) => ({
        key: clip.id,
        kind: clip.kind,
        seconds: clip.seconds,
        title: `${clip.name}, ${formatDuration(clip.seconds)}`,
      }));
  return (
    <div className="timeline">
      <div className="timeline-track" aria-hidden="true">
        {blocks.map((block) => (
          <span
            key={block.key}
            className={`timeline-block ${block.kind}`}
            style={{ width: `${Math.min(100, (block.seconds / maxSeconds) * 100)}%` }}
            title={block.title}
          />
        ))}
      </div>
      <p className="timeline-caption">
        {cutSeconds !== undefined && `Cut video ${formatDuration(Math.floor(cutSeconds))} · `}
        {formatDuration(usedSeconds)} of {formatDuration(maxSeconds)} used
      </p>
    </div>
  );
}
