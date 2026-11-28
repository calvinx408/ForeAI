import { describe, expect, it } from "vitest";
import { smashFactor, summarize } from "./sessionStats";
import type { SavedShot } from "./types";

function saved(carry: number | null, ball: number | null, club: number | null): SavedShot {
  return {
    number: "1",
    club: "Driver",
    shot_time: "",
    session_id: "s",
    session_name: "S",
    shot: {
      ball_speed: ball, launch_angle: null, spin_rate: null, spin_axis: null,
      dynamic_loft: null, angle_of_attack: null, club_path: null, face_to_path: null,
      club_speed: club, carry_distance: carry,
    },
  };
}

describe("session stats", () => {
  it("computes averages, best carry, and smash factor", () => {
    const stats = summarize([saved(200, 150, 100), saved(220, 140, 100)]);
    expect(stats.count).toBe(2);
    expect(stats.avgCarry).toBe(210);
    expect(stats.bestCarry).toBe(220);
    expect(stats.avgBallSpeed).toBe(145);
    expect(stats.avgSmash).toBeCloseTo(1.45, 6);
  });

  it("ignores missing values instead of counting them as zero", () => {
    const stats = summarize([saved(null, 150, null), saved(200, null, 100)]);
    expect(stats.avgCarry).toBe(200);
    expect(stats.avgBallSpeed).toBe(150);
    expect(stats.avgSmash).toBeNull();
  });

  it("returns empty stats for no shots", () => {
    expect(summarize([])).toEqual({ count: 0, avgCarry: null, bestCarry: null, avgBallSpeed: null, avgSmash: null });
  });

  it("does not divide by a zero club speed", () => {
    expect(smashFactor(150, 0)).toBeNull();
  });
});
