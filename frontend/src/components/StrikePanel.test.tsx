import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import StrikePanel from "./StrikePanel";

function reply(body: unknown) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 })));
}

afterEach(() => vi.unstubAllGlobals());

describe("StrikePanel", () => {
  it("shows the reading, what it was compared with, and that it is experimental", async () => {
    reply({ status: "ok", club: "iron7", wedge: false, label: "lower", position: -0.4, compared: 18 });
    render(<StrikePanel number="2224" />);
    expect(await screen.findByText("Lower on the face than usual")).toBeInTheDocument();
    expect(screen.getByText(/18 of your 7 iron shots/)).toBeInTheDocument();
    expect(screen.getByText("Experimental")).toBeInTheDocument();
    expect(screen.getByAltText(/band at the estimated strike height/)).toBeInTheDocument();
    expect(screen.getByText(/Heel or toe isn't known/)).toBeInTheDocument();
  });

  it("gives no reading when the photo is unclear", async () => {
    reply({ status: "unclear", club: "wedge_52", wedge: true });
    render(<StrikePanel number="2300" />);
    expect(await screen.findByText(/Couldn't read the club/)).toBeInTheDocument();
    expect(screen.queryByText("High")).not.toBeInTheDocument();
    expect(screen.queryByAltText(/estimated strike height/)).not.toBeInTheDocument();
  });

  it("offers a replay only when VIEW saved the frames", async () => {
    reply({ status: "ok", club: "iron7", label: "usual", position: 0, compared: 18, frames: 24 });
    const { unmount } = render(<StrikePanel number="2224" />);
    expect(await screen.findByRole("button", { name: /slow motion/ })).toBeEnabled();
    unmount();
    reply({ status: "ok", club: "iron7", label: "usual", position: 0, compared: 18, frames: 0 });
    render(<StrikePanel number="2224" />);
    await screen.findByText("About your usual height");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("is hidden for clubs it doesn't support", async () => {
    reply({ status: "unsupported" });
    const { container } = render(<StrikePanel number="2526" />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });
});
