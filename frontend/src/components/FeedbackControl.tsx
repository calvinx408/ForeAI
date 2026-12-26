import { useId, useState } from "react";
import type { Feedback, FeedbackInput, FeedbackReason } from "../types";

// Reason labels must match feedbackReasons in desktop/feedback.go.
const REASONS: ReadonlyArray<[FeedbackReason, string]> = [
  ["fault_wrong", "The fault is wrong"],
  ["cause_unclear", "The cause doesn't fit my swing"],
  ["fix_unclear", "The fix is unclear or hard to do"],
  ["other", "Something else"],
];
const NOTE_LIMIT = 500;

interface FeedbackControlProps {
  saved: Feedback | null;
  onSave: (feedback: FeedbackInput) => Promise<void>;
}

export default function FeedbackControl({ saved, onSave }: FeedbackControlProps) {
  const noteId = useId();
  const [editing, setEditing] = useState(!saved);
  const [helpful, setHelpful] = useState<boolean | null>(saved ? saved.helpful : null);
  const [reasons, setReasons] = useState<FeedbackReason[]>(saved?.reasons ?? []);
  const [note, setNote] = useState(saved?.note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(feedback: FeedbackInput) {
    setBusy(true);
    setError("");
    try {
      await onSave(feedback);
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function chooseHelpful() {
    setHelpful(true);
    void save({ helpful: true, reasons: [], note: "" });
  }

  function chooseNotHelpful() {
    setHelpful(false);
  }

  function toggleReason(key: FeedbackReason) {
    setReasons((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
    );
  }

  if (!editing && saved) {
    const reasonLabels = saved.reasons
      .map((key) => REASONS.find(([k]) => k === key)?.[1])
      .filter((label): label is string => Boolean(label));
    return (
      <div className="feedback feedback-saved">
        <span className="feedback-result">
          {saved.helpful ? "You marked this helpful." : "You marked this not helpful."}
          {!saved.helpful && reasonLabels.length > 0 && (
            <span className="muted"> {reasonLabels.join(" · ")}</span>
          )}
          {!saved.helpful && saved.note && <span className="muted"> “{saved.note}”</span>}
        </span>
        <button type="button" className="link-button" onClick={() => setEditing(true)}>
          Change
        </button>
      </div>
    );
  }

  return (
    <div className="feedback">
      <div className="feedback-question">
        <span>Was this coaching useful?</span>
        <div className="feedback-buttons">
          <button
            type="button"
            className={`vote vote-up ${helpful === true ? "is-selected" : ""}`}
            onClick={chooseHelpful}
            disabled={busy}
            aria-pressed={helpful === true}
          >
            Yes
          </button>
          <button
            type="button"
            className={`vote vote-down ${helpful === false ? "is-selected" : ""}`}
            onClick={chooseNotHelpful}
            disabled={busy}
            aria-pressed={helpful === false}
          >
            Not really
          </button>
        </div>
      </div>

      {helpful === false && (
        <div className="feedback-details">
          <p className="muted small">What was off? Pick any that apply.</p>
          <div className="chips" role="group" aria-label="Reasons">
            {REASONS.map(([key, label]) => (
              <button
                type="button"
                key={key}
                className={`chip ${reasons.includes(key) ? "is-on" : ""}`}
                aria-pressed={reasons.includes(key)}
                onClick={() => toggleReason(key)}
              >
                {label}
              </button>
            ))}
          </div>
          <label className="sr-only" htmlFor={noteId}>
            Optional note
          </label>
          <textarea
            id={noteId}
            className="note"
            rows={2}
            maxLength={NOTE_LIMIT}
            placeholder="Optional: what did the shot actually feel like?"
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <div className="feedback-actions">
            <span className="muted small">
              {note.length}/{NOTE_LIMIT}
            </span>
            <button
              type="button"
              className="primary"
              disabled={busy}
              onClick={() => save({ helpful: false, reasons, note })}
            >
              {busy ? "Saving…" : "Send feedback"}
            </button>
          </div>
        </div>
      )}

      {error && (
        <p className="alert small" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
