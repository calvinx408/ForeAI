// Experimental strike height for irons and wedges, read from VIEW's impact photo.
import { useEffect, useState } from "react";
import { getJson } from "../api";
import clubFaceUrl from "../assets/club-face.png";
import type { StrikeResponse } from "../types";

const LABELS = {
  higher: "Higher on the face than usual",
  usual: "About your usual height",
  lower: "Lower on the face than usual",
};

// VIEW can save the photo a moment after the numbers.
const PHOTO_RETRIES = 5;
const RETRY_MS = 1500;
const FRAME_MS = 130;

export default function StrikePanel({ number }: { number: string }) {
  const [strike, setStrike] = useState<StrikeResponse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    const load = (retries: number) => {
      getJson<StrikeResponse>(`/api/strikes/${number}`)
        .then((data) => {
          if (!active) return;
          setStrike(data);
          if (data.status === "no_photo" && retries > 0) {
            timer = window.setTimeout(() => load(retries - 1), RETRY_MS);
          }
        })
        .catch(() => active && setFailed(true));
    };
    setStrike(null);
    setFailed(false);
    load(PHOTO_RETRIES);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [number]);

  if (failed || strike?.status === "unsupported") return null;
  const club = strike?.club ? clubLabel(strike.club) : "";

  return (
    <section className="strike" aria-label="Strike height">
      <header className="strike-head">
        <h4>Strike height</h4>
        <span className="strike-tag">Experimental</span>
      </header>
      {!strike && <p className="muted small">Reading the impact photo…</p>}
      {strike && (
        <div className="strike-body">
          {strike.status !== "no_photo" && <StrikePhoto number={number} photo={strike.photo} show={strike.status !== "unclear"} frames={strike.frames ?? 0} />}
          <div className="strike-reading">
            <p className="strike-label">{message(strike)}</p>
            {strike.status === "ok" && (
              <div className="strike-scale" aria-hidden="true">
                <span>Low</span>
                <div className="strike-track">
                  <i style={{ left: `${50 + 50 * (strike.position ?? 0)}%` }} />
                </div>
                <span>High</span>
              </div>
            )}
            {strike.status === "ok" && (
              <p className="muted small">
                Compared with {strike.compared} of your {club} shots. Not checked against real strike marks.
                {strike.wedge && " Wedge readings haven't shown a clear link to ball flight yet."}
              </p>
            )}
          </div>
          {strike.status === "ok" && <FaceEstimate position={strike.position ?? 0} />}
        </div>
      )}
    </section>
  );
}

// The club-face picture (320 x 185 px) with a band at the estimated height. A band, not a dot,
// because the side-view photo can't tell heel from toe. The golfer's usual height is drawn at
// the picture's sweet spot, which is an assumption until it's checked against strike marks.
const FACE_CENTER_Y = 127;
const FACE_TRAVEL = 30;
const BAND_HEIGHT = 18;

function FaceEstimate({ position }: { position: number }) {
  const y = FACE_CENTER_Y - position * FACE_TRAVEL;
  return (
    <figure className="strike-face">
      <div className="impact-face-frame">
        <img src={clubFaceUrl} alt="Club face with a band at the estimated strike height" />
        <svg viewBox="0 0 320 185" aria-hidden="true">
          <rect x={70} y={y - BAND_HEIGHT / 2} width={188} height={BAND_HEIGHT} rx={BAND_HEIGHT / 2} />
        </svg>
      </div>
      <figcaption className="muted small">
        Estimated height on the face. Assumes your usual strike is at the sweet spot. Heel or toe isn't known.
      </figcaption>
    </figure>
  );
}

interface StrikePhotoProps {
  number: string;
  photo: StrikeResponse["photo"];
  show: boolean;
  frames: number;
}

function StrikePhoto({ number, photo, show, frames }: StrikePhotoProps) {
  const [loading, setLoading] = useState(false);
  const [frame, setFrame] = useState<number | null>(null);

  useEffect(() => {
    if (frame === null) return;
    const timer = window.setTimeout(() => setFrame(frame + 1 < frames ? frame + 1 : null), FRAME_MS);
    return () => window.clearTimeout(timer);
  }, [frame, frames]);

  const frameUrl = (index: number) => `/api/strikes/${number}/frames/${index}`;

  // Load every frame first so the replay doesn't stutter.
  async function play() {
    setLoading(true);
    await Promise.all(
      Array.from({ length: frames }, (_, index) => new Promise<void>((done) => {
        const image = new Image();
        image.onload = image.onerror = () => done();
        image.src = frameUrl(index);
      })),
    );
    setLoading(false);
    setFrame(0);
  }

  const { width, height } = photo ?? { width: 240, height: 180 };
  return (
    <div className="strike-view">
    <div className="strike-photo" style={{ aspectRatio: `${width} / ${height}` }}>
      <img src={frame === null ? `/api/strikes/${number}/photo` : frameUrl(frame)} alt="Side view of the club meeting the ball" />
      {photo && show && frame === null && <StrikeLines photo={photo} />}
    </div>
    {frames > 1 && (
      <button type="button" className="ghost small-button" disabled={loading || frame !== null} onClick={play}>
        {loading ? "Loading…" : frame !== null ? "Playing…" : "Replay impact in slow motion"}
      </button>
    )}
    </div>
  );
}

function StrikeLines({ photo }: { photo: NonNullable<StrikeResponse["photo"]> }) {
  const a = (photo.angle * Math.PI) / 180;
  const up = [-Math.sin(a), -Math.cos(a)];
  const { streak_x: x, streak_y: y, ball_x, ball_y, ball_r: r } = photo;
  const along = (ball_x - x) * up[0] + (ball_y - y) * up[1];
  const level = [x + along * up[0], y + along * up[1]];
  return (
    <svg viewBox={`0 0 ${photo.width} ${photo.height}`} aria-hidden="true">
      <circle className="strike-ball" cx={ball_x} cy={ball_y} r={r} />
      <line className="strike-club" x1={x + up[0] * r} y1={y + up[1] * r} x2={x - up[0] * r} y2={y - up[1] * r} />
      <line className="strike-level" x1={ball_x} y1={ball_y} x2={level[0]} y2={level[1]} />
      <circle className="strike-dot" cx={level[0]} cy={level[1]} r={3} />
    </svg>
  );
}

function message(strike: StrikeResponse): string {
  switch (strike.status) {
    case "ok":
      return LABELS[strike.label ?? "usual"];
    case "few_shots":
      return `Needs more shots with this club to compare (${strike.compared ?? 0} so far).`;
    case "no_photo":
      return "No impact photo for this shot.";
    case "unavailable":
      return "Install numpy and Pillow to turn this on.";
    default:
      return "Couldn't read the club clearly in this photo.";
  }
}

// iron7 -> 7 iron, wedge_pitching -> pitching wedge, wedge_52 -> 52° wedge
function clubLabel(name: string): string {
  const iron = name.match(/^iron(\d+)$/);
  if (iron) return `${iron[1]} iron`;
  const wedge = name.replace(/^wedge_/, "");
  return /^\d+$/.test(wedge) ? `${wedge}° wedge` : `${wedge} wedge`;
}
