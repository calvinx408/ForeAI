export default function Header({ status, statusError }) {
  const oc = status?.openconnect;
  const ollama = status?.ollama;

  let openconnectPill = { tone: "pending", text: "Checking monitor link…" };
  if (oc) {
    openconnectPill = oc.clients
      ? {
          tone: "ok",
          text: `Monitor connected${oc.last_device ? ` · ${oc.last_device}` : ""}`,
        }
      : { tone: "idle", text: `Waiting for monitor · port ${oc.port}` };
  }

  let ollamaPill = { tone: "pending", text: "Checking Ollama…" };
  if (ollama) {
    ollamaPill = ollama.connected
      ? { tone: "ok", text: `Ollama · ${ollama.models.length} model${ollama.models.length === 1 ? "" : "s"}` }
      : { tone: "bad", text: "Ollama offline" };
  }
  if (statusError) ollamaPill = { tone: "bad", text: "App status unavailable" };

  return (
    <header className="topbar">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">F</div>
        <div>
          <h1>ForeAI</h1>
          <p>Local swing coach · your data stays on this computer</p>
        </div>
      </div>
      <div className="pills">
        <StatusPill {...openconnectPill} />
        <StatusPill {...ollamaPill} />
      </div>
    </header>
  );
}

function StatusPill({ tone, text }) {
  return (
    <span className={`pill pill-${tone}`}>
      <span className="pill-dot" aria-hidden="true" />
      {text}
    </span>
  );
}
