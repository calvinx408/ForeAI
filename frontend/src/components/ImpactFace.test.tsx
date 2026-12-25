import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ImpactFace from "./ImpactFace";

describe("ImpactFace", () => {
  it("describes a high toe strike in words", () => {
    render(<ImpactFace impact={{ vertical_mm: 8, horizontal_mm: 6 }} />);
    expect(screen.getByRole("img")).toHaveAccessibleName("Club face. Impact high 8 mm, toe 6 mm");
    expect(screen.getByText("8 mm high, 6 mm toe")).toBeTruthy();
  });

  it("places the dot toward the toe and above the sweet spot for a high toe strike", () => {
    const { container } = render(<ImpactFace impact={{ vertical_mm: 10, horizontal_mm: 10 }} />);
    const dot = container.querySelector(".impact-face-dot") as HTMLElement;
    // Origin (163, 127); toe is left and high is up: 163 - 17.5 = 145.5 and 127 - 17.5 = 109.5.
    expect(dot.style.left).toBe(`${(145.5 / 320) * 100}%`);
    expect(dot.style.top).toBe(`${(109.5 / 185) * 100}%`);
  });

  it("describes a low heel strike in words", () => {
    render(<ImpactFace impact={{ vertical_mm: -4, horizontal_mm: -3 }} />);
    expect(screen.getByText("4 mm low, 3 mm heel")).toBeTruthy();
  });
});
