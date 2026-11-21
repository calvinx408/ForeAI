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
}

export default function SetupPanel({
  status,
  club,
  onClubChange,
  clubError,
  model,
  onModelChange,
}: SetupPanelProps) {
  const address = status
    ? `${status.openconnect.host === "0.0.0.0" ? status.openconnect.lan_ip : status.openconnect.host}:${status.openconnect.port}`
    : "…";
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
        <span className="field-label">Ollama model</span>
        <input
          list="installed-models"
          value={model}
          autoComplete="off"
          onChange={(event) => onModelChange(event.target.value)}
        />
        <datalist id="installed-models">
          {installed.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </label>
      <p className="muted small">
        Not installed yet? Run <code>ollama pull {model || "qwen3-coder:30b"}</code>.
      </p>

      <div className="connect-box">
        <p className="field-label">Connect your monitor</p>
        <p className="small">In the companion app, choose GSPro / OpenConnect and set the server to</p>
        <code className="address">{address}</code>
        <p className="muted small">
          Works with MLM2PRO and Uneekor EYE MINI when their companion app supports a custom
          OpenConnect server. No Bluetooth or USB connection is used.
        </p>
      </div>
    </section>
  );
}
