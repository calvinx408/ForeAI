import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ShotCard from "./ShotCard";
import type { ShotRecord } from "../types";

function makeShot(overrides: Partial<ShotRecord> = {}): ShotRecord {
  return {
    id: "11111111-2222-3333-4444-555555555555",
    device: "Uneekor",
    club: "7 Iron",
    estimates: null,
    impact: null,
    shot: {
      ball_speed: 120,
      launch_angle: null,
      spin_rate: 6100,
      spin_axis: null,
      dynamic_loft: null,
      angle_of_attack: null,
      club_path: null,
      face_to_path: null,
      club_speed: 85,
      carry_distance: 150,
    },
    received_at: "2026-11-21T10:00:00-08:00",
    status: "complete",
    analysis: {
      fault: "Too much spin",
      cause: "The ball is being struck a little low.",
      fix_type: "ball position",
      fix: "Move the ball one ball-width forward in your stance.",
      good_range: false,
      next_gain: "",
    },
    error: null,
    feedback: null,
    followups: [],
    ...overrides,
  };
}

const noop = vi.fn().mockResolvedValue(undefined);

describe("ShotCard", () => {
  it("shows the fault, cause, and fix with a plain-language tag", () => {
    render(<ShotCard shot={makeShot()} onFeedback={noop} onAsk={noop} />);
    expect(screen.getByRole("heading", { name: "Too much spin" })).toBeInTheDocument();
    expect(screen.getByText("The ball is being struck a little low.")).toBeInTheDocument();
    expect(screen.getByText("Ball position")).toBeInTheDocument();
    expect(screen.getByText(/Move the ball one ball-width forward/)).toBeInTheDocument();
  });

  it("still takes questions when coaching failed", () => {
    render(
      <ShotCard shot={makeShot({ status: "error", analysis: null, error: "Bad answer." })} onFeedback={noop} onAsk={noop} />,
    );
    expect(screen.getByLabelText("Your question about this shot")).toBeEnabled();
    expect(screen.queryByText("Will this fix my shot?")).not.toBeInTheDocument();
  });

  it("shows measurements with two decimals", () => {
    const shot = makeShot();
    shot.shot.carry_distance = 155.753502249;
    render(<ShotCard shot={shot} onFeedback={noop} onAsk={noop} />);
    expect(screen.getByText("155.75")).toBeInTheDocument();
    expect(screen.getByText("6100.00")).toBeInTheDocument();
  });

  it("lists only the metrics the monitor reported", () => {
    render(<ShotCard shot={makeShot()} onFeedback={noop} onAsk={noop} />);
    expect(screen.getByText("Carry")).toBeInTheDocument();
    expect(screen.getByText("Ball speed")).toBeInTheDocument();
    expect(screen.queryByText("Launch")).not.toBeInTheDocument();
    expect(screen.queryByText("Face to path")).not.toBeInTheDocument();
  });

  it("shows the next marginal gain only for good-range shots", () => {
    const good = makeShot({
      analysis: {
        fault: "Already in a good range for your 7 Iron.",
        cause: "Numbers look fine.",
        fix_type: "tempo",
        fix: "Smooth your transition.",
        good_range: true,
        next_gain: "A small tempo gain may add speed.",
      },
    });
    render(<ShotCard shot={good} onFeedback={noop} onAsk={noop} />);
    expect(screen.getByText(/Next marginal gain:/)).toBeInTheDocument();
  });

  it("shows a spinner while analyzing and an alert on error", () => {
    const { rerender } = render(
      <ShotCard shot={makeShot({ status: "analyzing", analysis: null })} onFeedback={noop} onAsk={noop} />
    );
    expect(screen.getByText(/Coach is reviewing this shot/)).toBeInTheDocument();
    rerender(
      <ShotCard
        shot={makeShot({ status: "error", analysis: null, error: "Ollama is offline." })}
        onFeedback={noop}
        onAsk={noop}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Ollama is offline.");
  });
});
