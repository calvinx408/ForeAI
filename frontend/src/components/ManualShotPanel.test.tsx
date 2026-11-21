import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import ManualShotPanel from "./ManualShotPanel";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ManualShotPanel", () => {
  it("rejects invalid JSON without calling the server", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<ManualShotPanel club="Driver" model="m" onSubmitted={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Shot data as JSON"), { target: { value: "{oops" } });
    await userEvent.click(screen.getByRole("button", { name: "Analyze shot" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Shot data must be valid JSON.");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("posts the shot with the selected club and model", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "x", status: "analyzing" }), {
        status: 202,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);
    const onSubmitted = vi.fn().mockResolvedValue(undefined);
    render(<ManualShotPanel club="7 Iron" model=" qwen3 " onSubmitted={onSubmitted} />);
    await userEvent.click(screen.getByRole("button", { name: "Analyze shot" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Sent.");
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.club).toBe("7 Iron");
    expect(body.model).toBe("qwen3");
    expect(body.shot.ball_speed).toBe(147.5);
    expect(onSubmitted).toHaveBeenCalled();
  });
});
