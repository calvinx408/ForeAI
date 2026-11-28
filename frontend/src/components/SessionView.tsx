import { useEffect, useState } from "react";
import { errorMessage, getJson } from "../api";
import { smashFactor, summarize } from "../sessionStats";
import type { SavedShot, SessionShotsResponse, SessionsResponse, SessionSummary } from "../types";

interface SessionViewProps {
  onCoach: (number: string) => Promise<void>;
}

function formatDate(iso: string): string {
  const date = iso ? new Date(iso) : null;
  return date && !Number.isNaN(date.getTime())
    ? date.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })
    : "";
}

function formatNumber(value: number | null, digits = 0): string {
  return value === null ? "—" : value.toFixed(digits);
}

export default function SessionView({ onCoach }: SessionViewProps) {
  const [sessions, setSessions] = useState<SessionSummary[] | null>(null);
  const [selected, setSelected] = useState("");
  const [shots, setShots] = useState<SavedShot[]>([]);
  const [error, setError] = useState("");
  const [coaching, setCoaching] = useState("");

  useEffect(() => {
    getJson<SessionsResponse>("/api/sessions")
      .then((data) => {
        setSessions(data.sessions);
        setSelected((current) => current || data.sessions[0]?.id || "");
      })
      .catch((err: unknown) => setError(errorMessage(err)));
  }, []);

  useEffect(() => {
    if (!selected) {
      setShots([]);
      return;
    }
    getJson<SessionShotsResponse>(`/api/sessions/${encodeURIComponent(selected)}/shots`)
      .then((data) => setShots(data.shots))
      .catch((err: unknown) => setError(errorMessage(err)));
  }, [selected]);

  async function coach(number: string) {
    setCoaching(number);
    setError("");
    try {
      await onCoach(number);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCoaching("");
    }
  }

  if (sessions === null && !error) {
    return <div className="empty-state"><p className="muted">Loading saved shots…</p></div>;
  }

  if (sessions && sessions.length === 0) {
    return (
      <div className="empty-state">
        <p className="empty-title">No saved shots yet</p>
        <p className="muted">Shots that Uneekor VIEW saves will appear here, grouped by session.</p>
      </div>
    );
  }

  const stats = summarize(shots);

  return (
    <div className="sessions">
      <div className="session-picker">
        <label className="field">
          <span className="field-label">Session</span>
          <select value={selected} onChange={(event) => setSelected(event.target.value)}>
            {sessions?.map((session) => (
              <option key={session.id} value={session.id}>
                {session.name} · {session.count} shot{session.count === 1 ? "" : "s"}
                {session.started ? ` · ${formatDate(session.started)}` : ""}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <p className="alert small" role="alert">{error}</p>}

      <dl className="stat-grid">
        <div className="stat"><dt>Shots</dt><dd>{stats.count}</dd></div>
        <div className="stat"><dt>Avg carry</dt><dd>{formatNumber(stats.avgCarry)}<span className="unit">yd</span></dd></div>
        <div className="stat"><dt>Best carry</dt><dd>{formatNumber(stats.bestCarry)}<span className="unit">yd</span></dd></div>
        <div className="stat"><dt>Avg ball speed</dt><dd>{formatNumber(stats.avgBallSpeed)}<span className="unit">mph</span></dd></div>
        <div className="stat"><dt>Avg smash</dt><dd>{formatNumber(stats.avgSmash, 2)}</dd></div>
      </dl>

      <div className="table-wrap">
        <table className="shot-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Time</th>
              <th>Club</th>
              <th>Carry</th>
              <th>Ball</th>
              <th>Smash</th>
              <th>Launch</th>
              <th>Spin</th>
              <th>Path</th>
              <th><span className="sr-only">Coach</span></th>
            </tr>
          </thead>
          <tbody>
            {shots.map((saved) => {
              const s = saved.shot;
              const smash = smashFactor(s.ball_speed, s.club_speed);
              return (
                <tr key={saved.number}>
                  <td className="muted">{saved.number}</td>
                  <td>{formatDate(saved.shot_time)}</td>
                  <td>{saved.club}</td>
                  <td>{formatNumber(s.carry_distance)}</td>
                  <td>{formatNumber(s.ball_speed)}</td>
                  <td>{formatNumber(smash, 2)}</td>
                  <td>{formatNumber(s.launch_angle, 1)}°</td>
                  <td>{formatNumber(s.spin_rate)}</td>
                  <td>{formatNumber(s.club_path, 1)}°</td>
                  <td>
                    <button
                      type="button"
                      className="ghost small-button"
                      disabled={coaching !== ""}
                      onClick={() => coach(saved.number)}
                    >
                      {coaching === saved.number ? "Sending…" : "Coach"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {shots.length === 0 && selected && <p className="muted small">No shots in this session.</p>}
    </div>
  );
}
