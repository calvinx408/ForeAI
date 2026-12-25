import { useId, useState } from "react";
import type { FormEvent } from "react";
import type { Turn } from "../types";

const QUICK_QUESTIONS = [
  "What was I trying to do?",
  "Will this fix my shot?",
  "What should I feel when it works?",
];

// Used when coaching failed, so there is no fix to ask about.
const UNCOACHED_QUESTIONS = ["What stands out in these numbers?", "What should I work on first?"];

interface FollowUpProps {
  shotId: string;
  coached?: boolean;
  turns: Turn[];
  onAsk: (shotId: string, question: string) => Promise<void>;
}

export default function FollowUp({ shotId, coached = true, turns, onAsk }: FollowUpProps) {
  const inputId = useId();
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = draft.trim();
    if (!question || busy) return;
    setBusy(true);
    setError("");
    try {
      await onAsk(shotId, question);
      setDraft("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="followup">
      <p className="followup-title">Ask about this shot</p>

      {turns.length > 0 && (
        <ul className="turns">
          {turns.map((turn, index) => (
            <li key={`${turn.asked_at}-${index}`} className="turn">
              <p className="turn-question">{turn.question}</p>
              <p className="turn-answer">{turn.answer}</p>
            </li>
          ))}
        </ul>
      )}

      <div className="chips" role="group" aria-label="Quick questions">
        {(coached ? QUICK_QUESTIONS : UNCOACHED_QUESTIONS).map((text) => (
          <button
            type="button"
            key={text}
            className="chip"
            disabled={busy}
            onClick={() => setDraft(text)}
          >
            {text}
          </button>
        ))}
      </div>

      <form className="followup-form" onSubmit={submit}>
        <label className="sr-only" htmlFor={inputId}>
          Your question about this shot
        </label>
        <input
          id={inputId}
          value={draft}
          maxLength={500}
          disabled={busy}
          placeholder="Ask in your own words"
          onChange={(event) => setDraft(event.target.value)}
        />
        <button type="submit" className="primary" disabled={busy || !draft.trim()}>
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      {busy && (
        <p className="muted small">The coach is reading this shot. This can take a little while.</p>
      )}
      {error && (
        <p className="alert small" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
