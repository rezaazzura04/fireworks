import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Info } from "lucide-react";
import { readFileSync } from "node:fs";
import { KpiCard } from "../components/KpiCard";

describe("Dashboard accessibility", () => {
  it("exposes KPI help on focus and hover, retaining it while focused", async () => {
    render(<KpiCard label="Test KPI" hint="An explanation" Icon={Info} value="1" sub="Details" />);
    const help = screen.getByRole("button", { name: "About Test KPI" });
    await userEvent.tab();
    expect(help).toHaveFocus();
    expect(screen.getByRole("tooltip")).toHaveTextContent("An explanation");
    await userEvent.hover(help);
    await userEvent.unhover(help);
    expect(screen.getByRole("tooltip")).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(help).toHaveFocus();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await userEvent.tab();
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    await userEvent.hover(help);
    expect(screen.getByRole("tooltip")).toBeVisible();
  });

  it("keeps muted and green text above 4.5:1 against both backgrounds", () => {
    const css = readFileSync("src/styles/tokens.css", "utf8");
    const luminance = (hex: string) => {
      const c = hex.match(/\w\w/g)!.map((s) => parseInt(s, 16) / 255).map((s) => s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4);
      return c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722;
    };
    for (const theme of ["light", "dark"]) {
      const block = css.split(`:root[data-theme="${theme}"]`)[1].split("}")[0];
      const color = (name: string) => luminance(block.match(new RegExp(`--${name}:\\s*#([0-9a-f]{6})`))![1]);
      for (const foreground of ["text-2", "ok"]) for (const background of ["bg", "panel"]) {
        const a = color(foreground), b = color(background);
        expect((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)).toBeGreaterThanOrEqual(4.5);
      }
    }
  });
});
