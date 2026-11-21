import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import FeedbackControl from "./FeedbackControl";
import type { Feedback } from "../types";

describe("FeedbackControl", () => {
  it("saves a Yes immediately with no reasons", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackControl saved={null} onSave={onSave} />);
    await userEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(onSave).toHaveBeenCalledWith({ helpful: true, reasons: [], note: "" });
  });

  it("asks for reasons on Not really and sends the chosen reasons and note", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    render(<FeedbackControl saved={null} onSave={onSave} />);
    await userEvent.click(screen.getByRole("button", { name: "Not really" }));
    await userEvent.click(screen.getByRole("button", { name: "The fault is wrong" }));
    await userEvent.type(screen.getByRole("textbox"), "Felt fine");
    await userEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    expect(onSave).toHaveBeenCalledWith({
      helpful: false,
      reasons: ["fault_wrong"],
      note: "Felt fine",
    });
  });

  it("shows a saved answer with a way to change it", () => {
    const saved: Feedback = {
      helpful: false,
      reasons: ["fix_unclear"],
      note: "Too hard",
      submitted_at: "2026-11-21T10:00:00-08:00",
    };
    render(<FeedbackControl saved={saved} onSave={vi.fn()} />);
    expect(screen.getByText("You marked this not helpful.")).toBeInTheDocument();
    expect(screen.getByText(/The fix is unclear or hard to do/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Change" })).toBeInTheDocument();
  });

  it("shows the server's error if saving fails", async () => {
    const onSave = vi.fn().mockRejectedValue(new Error("Shot not found."));
    render(<FeedbackControl saved={null} onSave={onSave} />);
    await userEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Shot not found.");
  });
});
