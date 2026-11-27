import type { StatusResponse } from "../types";
import Logo from "./Logo";

interface HeaderProps {
  status: StatusResponse | null;
  statusError: string;
}

type Tone = "ok" | "idle" | "bad" | "pending";

interface Pill {
  tone: Tone;
  text: string;
}

export default function Header({ status, statusError }: HeaderProps) {
  const uneekor = status?.uneekor;
  const ollama = status?.ollama;

  let uneekorPill: Pill = { tone: "pending", text: "Checking Uneekor VIEW…" };
  if (uneekor) {
    if (!uneekor.found) {
      uneekorPill = { tone: "bad", text: "Uneekor VIEW folder not found" };
    } else if (uneekor.shots_found > 0) {
      uneekorPill = {
        tone: "ok",
        text: `Uneekor VIEW · ${uneekor.shots_found} shot${uneekor.shots_found === 1 ? "" : "s"} today`,
      };
    } else {
      uneekorPill = { tone: "idle", text: "Watching Uneekor VIEW" };
    }
  }

  let ollamaPill: Pill = { tone: "pending", text: "Checking Ollama…" };
  if (ollama) {
    ollamaPill = ollama.connected
      ? {
          tone: "ok",
          text: `Ollama · ${ollama.models.length} model${ollama.models.length === 1 ? "" : "s"}`,
        }
      : { tone: "bad", text: "Ollama offline" };
  }
  if (statusError) ollamaPill = { tone: "bad", text: "App status unavailable" };

  return (
    <header className="topbar">
      <div className="brand">
        <Logo />
        <div>
          <h1>Fore<span className="brand-ai">AI</span></h1>
          <p>Local swing coach · your data stays on this computer</p>
        </div>
      </div>
      <div className="pills">
        <StatusPill {...uneekorPill} />
        <StatusPill {...ollamaPill} />
      </div>
    </header>
  );
}

function StatusPill({ tone, text }: Pill) {
  return (
    <span className={`pill pill-${tone}`}>
      <span className="pill-dot" aria-hidden="true" />
      {text}
    </span>
  );
}
