import type { FeedbackInput, ShotRecord } from "../types";
import ShotCard from "./ShotCard";

interface ShotFeedProps {
  shots: ShotRecord[];
  onFeedback: (shotId: string, feedback: FeedbackInput) => Promise<void>;
  onAsk: (shotId: string, question: string) => Promise<void>;
}

export default function ShotFeed({ shots, onFeedback, onAsk }: ShotFeedProps) {
  return (
    <div className="feed">
      <div className="feed-header">
        <h2>Recent shots</h2>
        <span className="muted small">Newest first · up to 25</span>
      </div>

      {shots.length === 0 ? (
        <div className="empty-state">
          <p className="empty-title">No shots yet</p>
          <p className="muted">
            Hit a shot with your monitor connected, or test one with the
            manual shot panel.
          </p>
        </div>
      ) : (
        shots.map((shot) => (
          <ShotCard key={shot.id} shot={shot} onFeedback={onFeedback} onAsk={onAsk} />
        ))
      )}
    </div>
  );
}
