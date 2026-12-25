import type { StatusResponse } from "../types";

const CLUBS: ReadonlyArray<[string, readonly string[]]> = [
  ["Woods & hybrids", ["Driver", "3 Wood", "5 Wood", "3 Hybrid", "4 Hybrid", "5 Hybrid"]],
  ["Irons", ["4 Iron", "5 Iron", "6 Iron", "7 Iron", "8 Iron", "9 Iron"]],
  ["Wedges", ["Pitching Wedge", "Gap Wedge", "Sand Wedge", "Lob Wedge"]],
];

interface SetupPanelProps {
  status: StatusResponse | null;
  club: string;
  onClubChange: (club: string) => void;
  clubError: string;
  model: string;
  onModelChange: (model: string) => void;
  aiEnabled: boolean;
  onAiChange: (enabled: boolean) => void;
}

export default function SetupPanel({
  status,
  club,
  onClubChange,
  clubError,
  model,
  onModelChange,
  aiEnabled,
  onAiChange,
}: SetupPanelProps) {
  const installed = status?.ollama.models ?? [];

  return (
    <section className="card">
      <h2>Setup</h2>

      <label className="field">
        <span className="field-label">Club you're using</span>
        <select value={club} onChange={(event) => onClubChange(event.target.value)}>
          {CLUBS.map(([group, options]) => (
            <optgroup key={group} label={group}>
              {options.map((option) => (
                <option key={option}>{option}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      {clubError && (
        <p className="alert small" role="alert">
          {clubError}
        </p>
      )}

      <label className="field">
        <span className="field-label">Ollama model for questions</span>
        <select value={model} onChange={(event) => onModelChange(event.target.value)}>
          {!installed.includes(model) && (
            <option value={model}>{model} (not installed)</option>
          )}
          {installed.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p className="muted small">
        Answers your questions about a shot. Coaching doesn't need it. Not installed yet? Run <code>ollama pull {model || "qwen3:8b"}</code>.
      </p>

      <fieldset className="field ai-toggle">
        <legend className="field-label">Coaching</legend>
        <label>
          <input
            type="radio"
            name="ai-enabled"
            checked={aiEnabled}
            onChange={() => onAiChange(true)}
          />{" "}
          On: suggest one thing to work on for each shot
        </label>
        <label>
          <input
            type="radio"
            name="ai-enabled"
            checked={!aiEnabled}
            onChange={() => onAiChange(false)}
          />{" "}
          Off: show numbers only
        </label>
      </fieldset>

      <div className="connect-box">
        <p className="field-label">Uneekor VIEW</p>
        <p className="small">
          Keep Uneekor VIEW open on this PC. ForeAI reads each shot from VIEW's
          shot folder as it's saved, so there's nothing to export or type.
        </p>
        <code className="address">{status?.uneekor.folder || "Looking for the shot folder…"}</code>
        {status && !status.uneekor.found && (
          <p className="alert small">
            This folder doesn't exist yet. Start Uneekor VIEW and hit a shot, or run
            ForeAI with --shot-dir to point at a different folder.
          </p>
        )}
      </div>
    </section>
  );
}
