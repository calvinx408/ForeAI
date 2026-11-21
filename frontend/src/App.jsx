import { useCallback, useEffect, useState } from "react";
import { getJson, postJson } from "./api.js";
import Header from "./components/Header.jsx";
import ShotFeed from "./components/ShotFeed.jsx";
import SetupPanel from "./components/SetupPanel.jsx";
import ManualShotPanel from "./components/ManualShotPanel.jsx";

const DEFAULT_MODEL = "qwen3-coder:30b";

export default function App() {
  const [status, setStatus] = useState(null);
  const [statusError, setStatusError] = useState("");
  const [shots, setShots] = useState([]);
  const [club, setClub] = useState(() => localStorage.getItem("foreai-club") || "");
  const [model, setModel] = useState(
    () => localStorage.getItem("foreai-model") || DEFAULT_MODEL
  );
  const [clubError, setClubError] = useState("");

  const refreshStatus = useCallback(async () => {
    try {
      const data = await getJson("/api/status");
      setStatus(data);
      setStatusError("");
      // First visit: adopt the club the server is already using.
      setClub((current) => current || data.openconnect.club);
    } catch (error) {
      setStatusError(`Could not read app status: ${error.message}`);
    }
  }, []);

  const refreshShots = useCallback(async () => {
    try {
      const data = await getJson("/api/shots");
      setShots(data.shots);
    } catch {
      // The status banner already reports connection problems.
    }
  }, []);

  useEffect(() => {
    refreshStatus();
    refreshShots();
    const statusTimer = setInterval(refreshStatus, 5000);
    const shotsTimer = setInterval(refreshShots, 1500);
    return () => {
      clearInterval(statusTimer);
      clearInterval(shotsTimer);
    };
  }, [refreshStatus, refreshShots]);

  useEffect(() => {
    if (!club) return;
    localStorage.setItem("foreai-club", club);
    postJson("/api/settings", { club })
      .then(() => setClubError(""))
      .catch((error) => setClubError(error.message));
  }, [club]);

  useEffect(() => {
    localStorage.setItem("foreai-model", model);
  }, [model]);

  async function submitFeedback(shotId, feedback) {
    await postJson(`/api/shots/${shotId}/feedback`, feedback);
    await refreshShots();
  }

  return (
    <>
      <Header status={status} statusError={statusError} />
      <main className="layout">
        <section className="feed-column" aria-label="Recent shots">
          <ShotFeed shots={shots} onFeedback={submitFeedback} />
        </section>
        <aside className="side-column">
          <SetupPanel
            status={status}
            club={club}
            onClubChange={setClub}
            clubError={clubError}
            model={model}
            onModelChange={setModel}
          />
          <ManualShotPanel
            club={club}
            model={model}
            onSubmitted={refreshShots}
          />
        </aside>
      </main>
    </>
  );
}
