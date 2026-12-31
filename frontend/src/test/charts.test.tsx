import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BarChart } from "../components/BarChart";
import { niceTicks, rolling7 } from "../components/charts";
import { HBarList } from "../components/HBarList";

describe("niceTicks", () => {
  it("starts at 0, is evenly spaced and covers the max", () => {
    for (const max of [1, 7, 93, 1234, 18554, 0.4]) {
      const t = niceTicks(max);
      expect(t[0]).toBe(0);
      expect(t[t.length - 1]).toBeGreaterThanOrEqual(max);
      const step = t[1] - t[0];
      t.slice(1).forEach((v, i) => expect(v - t[i]).toBeCloseTo(step, 9));
    }
    expect(niceTicks(18554)).toEqual([0, 5000, 10000, 15000, 20000]);
  });
  it("handles empty/zero/NaN", () => {
    expect(niceTicks(0)).toEqual([0, 1]);
    expect(niceTicks(NaN)).toEqual([0, 1]);
  });
});

describe("rolling7", () => {
  const days = (n: number, skip: number[] = []) => Array.from({ length: n }, (_, i) => i).filter((i) => !skip.includes(i))
    .map((i) => ({ bucket: `2026-08-${String(i + 1).padStart(2, "0")}`, value: i + 1 }));
  it("is null until 7 consecutive days exist, then the trailing mean", () => {
    const r = rolling7(days(9));
    expect(r.slice(0, 6)).toEqual([null, null, null, null, null, null]);
    expect(r[6]).toBe(4);   // mean(1..7)
    expect(r[8]).toBe(6);   // mean(3..9)
  });
  it("never averages across a gap in the data", () => {
    const r = rolling7(days(10, [4]));       // day 5 missing
    expect(r.every((v) => v === null)).toBe(true);
  });
});

describe("BarChart", () => {
  const pts = [{ label: "2026-08-27", value: 10 }, { label: "2026-08-28", value: 30, partial: true }, { label: "2026-08-29", value: 20 }];
  it("renders one labelled bar per point with an accessible summary", () => {
    render(<BarChart title="Daily detections" unit="detections" points={pts} />);
    expect(screen.getByRole("group", { name: /Daily detections: 3 values from 2026-08-27 to 2026-08-29; peak 30 detections on 2026-08-28/ })).toBeInTheDocument();
    expect(screen.getByLabelText("2026-08-28: 30 detections (partial period)")).toBeInTheDocument();
    expect(screen.getByLabelText("2026-08-27: 10 detections")).toBeInTheDocument();
  });
  it("bar heights are proportional to values (axis starts at 0)", () => {
    const { container } = render(<BarChart title="t" unit="u" points={pts} />);
    const h = [...container.querySelectorAll("rect[tabindex]")].map((r) => Number(r.getAttribute("height")));
    expect(h[1] / h[0]).toBeCloseTo(3, 1);
    expect(h[2] / h[0]).toBeCloseTo(2, 1);
  });
  it("shows a tooltip on hover/focus and hides it after", () => {
    render(<BarChart title="t" unit="detections" points={pts} />);
    const bar = screen.getByLabelText("2026-08-28: 30 detections (partial period)");
    expect(screen.queryByTestId("tooltip")).toBeNull();
    fireEvent.focus(bar);
    expect(screen.getByTestId("tooltip")).toHaveTextContent("30 detections");
    fireEvent.blur(bar);
    expect(screen.queryByTestId("tooltip")).toBeNull();
  });
  it("uses theme variables only (no hard-coded colors besides tokens)", () => {
    const { container } = render(<BarChart title="t" unit="u" points={pts} line={[null, 15, 18]} />);
    const colors = [...container.querySelectorAll("[fill],[stroke]")].flatMap((e) => [e.getAttribute("fill"), e.getAttribute("stroke")]).filter((c) => c && c !== "none");
    expect(colors.every((c) => c!.startsWith("var(--"))).toBe(true);
    expect(container.querySelectorAll("polyline")).toHaveLength(1); // line breaks at null: only the 2-point segment
  });
  it("renders nothing for no data (the page shows an empty state instead)", () => {
    const { container } = render(<BarChart title="t" unit="u" points={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("HBarList", () => {
  it("scales widths to the max and shows numeric labels", () => {
    const { container } = render(<HBarList ariaLabel="x" items={[{ key: "a", label: "A", value: 100, display: "100" }, { key: "b", label: "B", value: 50, display: "50" }]} />);
    const w = [...container.querySelectorAll(".hb-fill")].map((e) => (e as HTMLElement).style.width);
    expect(w).toEqual(["100%", "50%"]);
    expect(screen.getByText("50")).toBeInTheDocument();
  });
});
