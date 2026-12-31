import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeSelector } from "../components/ThemeSelector";
import { ThemeProvider } from "../theme/ThemeProvider";

let listeners: (() => void)[] = [];
let systemLight = false;
beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  listeners = [];
  systemLight = false;
  window.matchMedia = vi.fn().mockImplementation(() => ({
    get matches() { return systemLight; },
    addEventListener: (_: string, cb: () => void) => listeners.push(cb),
    removeEventListener: (_: string, cb: () => void) => { listeners = listeners.filter((l) => l !== cb); },
  })) as unknown as typeof window.matchMedia;
});

const setup = () => render(<ThemeProvider><ThemeSelector /></ThemeProvider>);
const theme = () => document.documentElement.dataset.theme;

describe("theme system", () => {
  it("defaults to System and resolves from the OS", () => {
    systemLight = true;
    setup();
    expect(screen.getByRole("radio", { name: "System" })).toBeChecked();
    expect(theme()).toBe("light");
  });

  it("explicit Dark/Light apply immediately and persist; System clears the override", async () => {
    setup();
    await userEvent.click(screen.getByRole("radio", { name: "Light" }));
    expect(theme()).toBe("light");
    expect(localStorage.getItem("ifi-theme")).toBe("light");
    await userEvent.click(screen.getByRole("radio", { name: "Dark" }));
    expect(theme()).toBe("dark");
    await userEvent.click(screen.getByRole("radio", { name: "System" }));
    expect(localStorage.getItem("ifi-theme")).toBeNull();
  });

  it("restores a stored preference on load", () => {
    localStorage.setItem("ifi-theme", "light");
    setup();
    expect(screen.getByRole("radio", { name: "Light" })).toBeChecked();
    expect(theme()).toBe("light");
  });

  it("System mode follows OS changes live; explicit mode ignores them", async () => {
    setup();
    expect(theme()).toBe("dark");
    systemLight = true;
    act(() => listeners.forEach((l) => l()));
    expect(theme()).toBe("light");
    await userEvent.click(screen.getByRole("radio", { name: "Dark" }));
    systemLight = false; systemLight = true;
    act(() => listeners.forEach((l) => l()));
    expect(theme()).toBe("dark");
  });

  it("arrow keys move selection (keyboard operable)", async () => {
    setup();
    screen.getByRole("radio", { name: "System" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("radio", { name: "Dark" })).toBeChecked();
  });
});
