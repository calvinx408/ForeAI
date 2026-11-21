import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import FollowUp from "./FollowUp";

describe("FollowUp", () => {
  it("fills the question box from a quick question", async () => {
    render(<FollowUp shotId="abc" turns={[]} onAsk={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Will this fix my shot?" }));
    expect(screen.getByRole("textbox")).toHaveValue("Will this fix my shot?");
  });

  it("sends the trimmed question and clears the box", async () => {
    const onAsk = vi.fn().mockResolvedValue(undefined);
    render(<FollowUp shotId="abc" turns={[]} onAsk={onAsk} />);
    await userEvent.type(screen.getByRole("textbox"), "  What was I trying to do?  ");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(onAsk).toHaveBeenCalledWith("abc", "What was I trying to do?");
    expect(await screen.findByRole("textbox")).toHaveValue("");
  });

  it("disables Ask until something is typed", () => {
    render(<FollowUp shotId="abc" turns={[]} onAsk={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  });

  it("shows earlier questions and answers", () => {
    render(
      <FollowUp
        shotId="abc"
        turns={[{ question: "Why left?", answer: "Likely a push.", asked_at: "t1" }]}
        onAsk={vi.fn()}
      />
    );
    expect(screen.getByText("Why left?")).toBeInTheDocument();
    expect(screen.getByText("Likely a push.")).toBeInTheDocument();
  });

  it("keeps the question and shows the error when asking fails", async () => {
    const onAsk = vi.fn().mockRejectedValue(new Error("Ollama is offline."));
    render(<FollowUp shotId="abc" turns={[]} onAsk={onAsk} />);
    await userEvent.type(screen.getByRole("textbox"), "Hello?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ollama is offline.");
    expect(screen.getByRole("textbox")).toHaveValue("Hello?");
  });
});
