import type { SavedShot } from "./types";

export interface SessionStats {
  count: number;
  avgCarry: number | null;
  bestCarry: number | null;
  avgBallSpeed: number | null;
  avgSmash: number | null;
}

function mean(values: number[]): number | null {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

// Smash factor = ball speed / club speed. Only computed when both are measured.
export function smashFactor(ballSpeed: number | null, clubSpeed: number | null): number | null {
  return ballSpeed !== null && clubSpeed !== null && clubSpeed > 0 ? ballSpeed / clubSpeed : null;
}

export function summarize(shots: SavedShot[]): SessionStats {
  const carries = shots.map((s) => s.shot.carry_distance).filter((v): v is number => v !== null);
  const balls = shots.map((s) => s.shot.ball_speed).filter((v): v is number => v !== null);
  const smashes = shots
    .map((s) => smashFactor(s.shot.ball_speed, s.shot.club_speed))
    .filter((v): v is number => v !== null);
  return {
    count: shots.length,
    avgCarry: mean(carries),
    bestCarry: carries.length ? Math.max(...carries) : null,
    avgBallSpeed: mean(balls),
    avgSmash: mean(smashes),
  };
}
