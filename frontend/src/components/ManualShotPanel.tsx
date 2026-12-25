import { useState } from "react";
import { errorMessage, postJson } from "../api";

const SAMPLE = {
  ball_speed: 147.5,
  launch_angle: 14.3,
  spin_rate: 3250,
  spin_axis: -3.2,
  dynamic_loft: 16.8,
  angle_of_attack: 2.1,
  face_to_path: 1.4,
  club_speed: 99.2,
  carry_distance: 242,
  impact: { vertical_mm: 2, horizontal_mm: -3 },
};

interface ManualShotPanelProps {
  club: string;
  model: string;
  onSubmitted: () => Promise<void>;
}

interface Message {
  tone: "" | "ok" | "error";
  text: string;
}

export default function ManualShotPanel({ club, model, onSubmitted }: ManualShotPanelProps) {
  const [text, setText] = useState(JSON.stringify(SAMPLE, null, 2));
  const [message, setMessage] = useState<Message>({ tone: "", text: "" });
  const [busy, setBusy] = useState(false);

  async function analyze() {
    setMessage({ tone: "", text: "" });
    let shot: unknown;
    try {
      shot = JSON.parse(text);
    } catch {
      setMessage({ tone: "error", text: "Shot data must be valid JSON." });
      return;
    }
    setBusy(true);
    try {
      // "impact" sits beside the shot numbers in the JSON, but the server expects it at the top level.
      let impact: unknown = undefined;
      let numbers: unknown = shot;
      if (shot && typeof shot === "object" && !Array.isArray(shot) && "impact" in shot) {
        const { impact: found, ...rest } = shot as Record<string, unknown>;
        impact = found;
        numbers = rest;
      }
      await postJson("/api/analyze", { shot: numbers, impact, model: model.trim(), club });
      setMessage({ tone: "ok", text: "Sent. The result appears in Recent shots." });
      await onSubmitted();
    } catch (error) {
      setMessage({ tone: "error", text: errorMessage(error) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <h2>Test a shot</h2>
      <p className="muted small">
        Paste shot data using ForeAI field names to test coaching without a shot from VIEW.
      </p>
      <textarea
        className="json-input"
        spellCheck="false"
        value={text}
        onChange={(event) => setText(event.target.value)}
        aria-label="Shot data as JSON"
      />
      <div className="actions">
        <button type="button" className="primary" onClick={analyze} disabled={busy}>
          {busy ? "Sending…" : "Analyze shot"}
        </button>
        <button
          type="button"
          className="ghost"
          onClick={() => setText(JSON.stringify(SAMPLE, null, 2))}
        >
          Reset sample
        </button>
      </div>
      {message.text && (
        <p className={message.tone === "error" ? "alert small" : "ok-text small"} role="status">
          {message.text}
        </p>
      )}
      <details className="glossary">
        <summary>Quick terms</summary>
        <ul>
          <li>
            <strong>Dynamic loft</strong>: the loft the clubface has at impact.
          </li>
          <li>
            <strong>Attack angle</strong>: whether the clubhead is moving up or down when it hits
            the ball.
          </li>
          <li>
            <strong>Face to path</strong>: where the clubface points compared with the direction
            the club is swinging.
          </li>
        </ul>
      </details>
    </section>
  );
}
