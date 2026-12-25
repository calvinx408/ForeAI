import { METRICS } from "../api";
import type { FeedbackInput, FixType, ShotRecord, ShotStatus } from "../types";
import FeedbackControl from "./FeedbackControl";
import ImpactFace from "./ImpactFace";
import FollowUp from "./FollowUp";
import StrikePanel from "./StrikePanel";

const FIX_LABELS: Record<FixType, string> = {
  "tee height": "Tee height",
  "ball position": "Ball position",
  "dynamic loft": "Dynamic loft",
  "club path": "Club path",
  grip: "Grip",
  tempo: "Tempo",
};

interface ShotCardProps {
  shot: ShotRecord;
  onFeedback: (shotId: string, feedback: FeedbackInput) => Promise<void>;
  onAsk: (shotId: string, question: string) => Promise<void>;
}

export default function ShotCard({ shot, onFeedback, onAsk }: ShotCardProps) {
  const { analysis, status, error, shot: numbers } = shot;
  const measured = METRICS.filter(({ key }) => numbers[key] != null);

  return (
    <article className={`shot-card shot-${status}`}>
      <header className="shot-head">
        <div className="shot-title">
          <span className="club-chip">{shot.club}</span>
          <span className="muted small">
            {shot.device} · {formatTime(shot.received_at)}
          </span>
        </div>
        <StatusBadge status={status} />
      </header>

      {status === "analyzing" && (
        <div className="analyzing">
          <span className="spinner" aria-hidden="true" />
          Coach is reviewing this shot…
        </div>
      )}

      {status === "off" && (
        <p className="muted small">Coaching is off. Turn it on in Setup to get advice for shots.</p>
      )}

      {status === "error" && (
        <div className="alert" role="alert">
          <strong>No coaching for this shot.</strong> {error}
        </div>
      )}

      {analysis && (
        <div className="coaching">
          <h3 className={analysis.good_range ? "fault good" : "fault"}>{analysis.fault}</h3>
          <p className="cause">{analysis.cause}</p>

          <div className="fix">
            <span className="fix-tag">{FIX_LABELS[analysis.fix_type] ?? analysis.fix_type}</span>
            <p>{analysis.fix}</p>
          </div>

          {analysis.good_range && analysis.next_gain && (
            <p className="next-gain">
              <strong>Next marginal gain:</strong> {analysis.next_gain}
            </p>
          )}
        </div>
      )}

      {measured.length > 0 && (
        <dl className="metrics">
          {measured.map(({ key, label, unit }) => (
            <div className="metric" key={key}>
              <dt>{label}</dt>
              <dd>
                {numbers[key]?.toFixed(2)}
                <span className="unit">{unit}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}

      {shot.impact && (
        <div className="impact">
          <ImpactFace impact={shot.impact} />
        </div>
      )}

      {shot.saved_shot && <StrikePanel number={shot.saved_shot} />}

      {shot.estimates && (
        <div className="estimates">
          <p className="muted small">
            Estimated from launch data, not measured by the monitor:
          </p>
          <dl className="metrics">
            <div className="metric">
              <dt>Spin loft (est.)</dt>
              <dd>
                {shot.estimates.spin_loft.toFixed(2)}
                <span className="unit">°</span>
              </dd>
            </div>
            <div className="metric">
              <dt>Face to path (est.)</dt>
              <dd>
                {shot.estimates.face_to_path.toFixed(2)}
                <span className="unit">°</span>
              </dd>
            </div>
          </dl>
        </div>
      )}

      {analysis && (
        <FeedbackControl
          key={shot.id}
          saved={shot.feedback}
          onSave={(feedback) => onFeedback(shot.id, feedback)}
        />
      )}

      {(analysis || status === "error") && (
        <FollowUp shotId={shot.id} coached={analysis !== null} turns={shot.followups} onAsk={onAsk} />
      )}
    </article>
  );
}

function StatusBadge({ status }: { status: ShotStatus }) {
  const labels: Record<ShotStatus, string> = {
    analyzing: "Analyzing",
    complete: "Coached",
    error: "Error",
    off: "Coaching off",
  };
  return <span className={`status-badge status-${status}`}>{labels[status]}</span>;
}

function formatTime(iso: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}
