import { useCallback, useEffect, useState } from "react";
import { errorMessage, getJson, postJson } from "./api";
import Header from "./components/Header";
import ShotFeed from "./components/ShotFeed";
import SetupPanel from "./components/SetupPanel";
import ManualShotPanel from "./components/ManualShotPanel";
import SessionView from "./components/SessionView";
import type {
  Club,
  FeedbackInput,
  ShotRecord,
  ShotsResponse,
  StatusResponse,
} from "./types";

const DEFAULT_MODEL = "qwen3:8b";

export default function App() {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [statusError, setStatusError] = useState("");
  const [shots, setShots] = useState<ShotRecord[]>([]);
  const [club, setClub] = useState<Club>(() => localStorage.getItem("foreai-club") || "");
  const [model, setModel] = useState<string>(
    () => localStorage.getItem("foreai-model") || DEFAULT_MODEL
  );
  const [aiEnabled, setAiEnabled] = useState<boolean>(
    () => localStorage.getItem("foreai-ai") !== "off"
  );
  const [clubError, setClubError] = useState("");
  const [view, setView] = useState<"live" | "sessions">("live");

  const refreshStatus = useCallback(async () => {
    try {
      const data = await getJson<StatusResponse>("/api/status");
      setStatus(data);
      setStatusError("");
      // First visit: adopt the club the server is already using.
      setClub((current) => current || data.uneekor.club);
    } catch (error) {
      setStatusError(`Could not read app status: ${errorMessage(error)}`);
    }
  }, []);

  const refreshShots = useCallback(async () => {
    try {
      const data = await getJson<ShotsResponse>("/api/shots");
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
      .catch((error: unknown) => setClubError(errorMessage(error)));
  }, [club]);

  useEffect(() => {
    localStorage.setItem("foreai-ai", aiEnabled ? "on" : "off");
    postJson("/api/settings", { ai_enabled: aiEnabled }).catch(() => {
      // The status banner already reports connection problems.
    });
  }, [aiEnabled]);

  useEffect(() => {
    localStorage.setItem("foreai-model", model);
    // Uneekor shots are analyzed on the server, so it needs to know the choice too.
    postJson("/api/settings", { model }).catch(() => {
      // The status banner already reports connection problems.
    });
  }, [model]);

  async function submitFeedback(shotId: string, feedback: FeedbackInput): Promise<void> {
    await postJson(`/api/shots/${shotId}/feedback`, feedback);
    await refreshShots();
  }

  async function askAboutShot(shotId: string, question: string): Promise<void> {
    await postJson(`/api/shots/${shotId}/ask`, { question });
    await refreshShots();
  }

  // Coach a saved shot: it joins Recent shots, so switch back to the live view.
  async function coachSavedShot(number: string): Promise<void> {
    await postJson(`/api/history/${number}/coach`, {});
    setView("live");
    await refreshShots();
  }

  return (
    <>
      <Header status={status} statusError={statusError} />
      <main className="layout">
        <section className="feed-column" aria-label={view === "live" ? "Recent shots" : "Saved sessions"}>
          <div className="view-tabs" role="tablist" aria-label="View">
            <button
              type="button"
              role="tab"
              aria-selected={view === "live"}
              className={view === "live" ? "tab is-on" : "tab"}
              onClick={() => setView("live")}
            >
              Recent shots
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === "sessions"}
              className={view === "sessions" ? "tab is-on" : "tab"}
              onClick={() => setView("sessions")}
            >
              Sessions
            </button>
          </div>
          {view === "live" ? (
            <ShotFeed shots={shots} onFeedback={submitFeedback} onAsk={askAboutShot} />
          ) : (
            <SessionView onCoach={coachSavedShot} />
          )}
        </section>
        <aside className="side-column">
          <SetupPanel
            status={status}
            club={club}
            onClubChange={setClub}
            clubError={clubError}
            model={model}
            onModelChange={setModel}
            aiEnabled={aiEnabled}
            onAiChange={setAiEnabled}
          />
          <ManualShotPanel club={club} model={model} onSubmitted={refreshShots} />
        </aside>
      </main>
    </>
  );
}
