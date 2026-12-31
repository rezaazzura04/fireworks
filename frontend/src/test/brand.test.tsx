import { render, screen, waitFor } from "@testing-library/react";
import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("maplibre-gl", () => {
  class M { on() {} addControl() {} remove() {} getSource() {} getLayer() {} setStyle() {} fitBounds() {} getCanvas() { return { style: {} }; } isStyleLoaded() { return true; } }
  class S { constructor(..._a: unknown[]) {} }
  return {
    Map: M,
    NavigationControl: S,
    ScaleControl: S,
    Popup: S,
  };
});
import { BRAND, FLAME_PATH } from "../brand";
import { AppShell } from "../components/AppShell";
import { BrandMark } from "../components/BrandMark";
import { FilterProvider } from "../filters/FilterContext";
import { ThemeProvider } from "../theme/ThemeProvider";

const root = resolve(__dirname, "../..");
const read = (rel: string) => readFileSync(resolve(root, rel), "utf8");
const health = {
  api: { status: "ok" }, database: { status: "ok", observation_count: 1 },
  firms: { key_configured: true, last_attempt_status: "ok", last_attempt_error: null, last_attempt_at: null, last_successful_ingest_at: "2026-08-28T00:15:00Z", ingest_running: false },
  observations: { latest_acquisition_utc: "2026-08-28T00:00:00Z", age_minutes: 10, freshness: "recent", stale_after_minutes: 360 },
  data_status: { state: "fresh", ingest_failed: false, never_succeeded: false, observation_stale: false, ingest_overdue: false, last_success_age_minutes: 3 },
  scheduler: { enabled: true, running: true, interval_minutes: 15, ticks: 2, last_tick_at: null, last_result: "ok", last_error: null, note: null },
};
beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () =>
    url.startsWith("/api/health") ? health : url.startsWith("/api/points") ? { type: "FeatureCollection", features: [], meta: { total: 0, returned: 0, truncated: false, limit: 1 } }
    : url.startsWith("/api/summary") ? { detections: 0, high_confidence: 0, frp_sum_mw: 0, frp_missing_count: 0 } : url.startsWith("/api/facets") ? { satellites: [] }
    : { total: 0, items: [], meta: { export_max_rows: 1000 } } }) as Response));
});
const shell = () => render(<ThemeProvider><FilterProvider><AppShell /></FilterProvider></ThemeProvider>);

describe("brand identity", () => {
  it("states the product name, descriptor and tagline exactly", () => {
    expect(BRAND).toEqual({ name: "FireWorks", descriptor: "Indonesia Fire Intelligence", tagline: "See the Heat. Understand the Risk." });
  });

  it("shows FireWorks with the descriptor in the sidebar and the old all-caps title nowhere", async () => {
    shell();
    const side = document.querySelector("aside.sidebar") as HTMLElement;
    expect(side.querySelector(".logo-name")).toHaveTextContent("FireWorks");
    expect(side.querySelector(".logo-sub")).toHaveTextContent("Indonesia Fire Intelligence");
    expect(side.querySelector(".logo svg.brand-mark")).not.toBeNull();
    expect(side).toHaveTextContent("See the Heat. Understand the Risk.");
    expect(document.body.textContent).not.toContain("INDONESIA FIRE INTELLIGENCE");
    await waitFor(() => expect(document.querySelector(".page-title")).not.toBeNull());
  });

  it("keeps exactly one h1 (the page title) and a decorative compact brand in the header", async () => {
    shell();
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const compact = document.querySelector("header .brand-compact") as HTMLElement;
    expect(compact).not.toBeNull();
    expect(compact.getAttribute("aria-hidden")).toBe("true");
    expect(compact).toHaveTextContent("FireWorks");
  });

  it("brand mark is decorative by default and labelled when a title is given", () => {
    const { container, rerender } = render(<BrandMark />);
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    rerender(<BrandMark title="FireWorks" />);
    const svg = container.querySelector("svg")!;
    expect(svg.getAttribute("role")).toBe("img");
    expect(svg.getAttribute("aria-label")).toBe("FireWorks");
    expect(svg.innerHTML).toContain("var(--accent)");
    expect(svg.innerHTML).toContain("currentColor");
  });

  it("About page carries the identity and keeps the methodology wording", async () => {
    shell();
    (await screen.findByRole("button", { name: /About & Methodology/ })).click();
    expect(await screen.findByText("See the Heat. Understand the Risk.")).toBeInTheDocument();
    expect(screen.getByText(/FireWorks shows satellite active-fire/)).toBeInTheDocument();
    expect(document.body.textContent).toContain("Not a confirmed fire");
  });
});

describe("document metadata, favicon and loading screen (index.html)", () => {
  const html = read("index.html");
  it("sets the title, description and colour metadata", () => {
    expect(html).toContain("<title>FireWorks — Indonesia Fire Intelligence</title>");
    expect(html).toMatch(/<meta name="description" content="[^"]*See the Heat\. Understand the Risk\./);
    expect(html).toContain('<meta name="application-name" content="FireWorks" />');
    expect(html).toMatch(/<meta name="theme-color" content="#0b1118" media="\(prefers-color-scheme: dark\)"/);
  });
  it("links the SVG favicon and the file exists", () => {
    expect(html).toContain('<link rel="icon" type="image/svg+xml" href="/favicon.svg" />');
    expect(read("public/favicon.svg")).toContain("<svg");
  });
  it("ships a self-contained loading screen with the brand, replaced when the app mounts", () => {
    const boot = html.slice(html.indexOf('<div id="root">'), html.indexOf("</body>"));
    expect(boot).toContain('class="boot"');
    expect(boot).toContain("FireWorks");
    expect(boot).toContain("Indonesia Fire Intelligence");
    expect(boot).toContain("See the Heat. Understand the Risk.");
    expect(html).not.toMatch(/https?:\/\//);                                   // no external fetch before the app mounts
  });
  it("keeps the flash-free theme script and the existing storage key", () => {
    expect(html).toContain('localStorage.getItem("ifi-theme")');
    expect(read("src/theme/theme.ts")).toContain('"ifi-theme"');
    for (const f of ["index.html", "src/theme/theme.ts", "src/theme/ThemeProvider.tsx"]) expect(read(f)).not.toMatch(/fireworks-theme|fw-theme/);
  });
  it("keeps the same flame path in the component, the loading screen and every SVG asset", () => {
    expect(html).toContain(FLAME_PATH);
    for (const f of ["fireworks-mark.svg", "fireworks-mark-mono.svg", "fireworks-logo.svg", "fireworks-logo-on-dark.svg", "favicon.svg"]) expect(read(`public/${f}`)).toContain(FLAME_PATH);
  });
});

describe("logo assets", () => {
  const files = ["fireworks-logo.svg", "fireworks-logo-on-dark.svg", "fireworks-mark.svg", "fireworks-mark-mono.svg", "favicon.svg"];
  it("ships exactly the five assets (primary light and dark, mark, monochrome, favicon)", () => {
    expect(readdirSync(resolve(root, "public")).sort()).toEqual([...files].sort());
  });
  it.each(files)("%s is well-formed SVG with a viewBox, a title and no scripts, fonts or external references", (f) => {
    const doc = new DOMParser().parseFromString(read(`public/${f}`), "image/svg+xml");
    expect(doc.querySelector("parsererror")).toBeNull();
    const svg = doc.documentElement;
    expect(svg.tagName).toBe("svg");
    expect(svg.getAttribute("viewBox")).toBeTruthy();
    expect(doc.querySelector("title")).not.toBeNull();
    const src = read(`public/${f}`);
    expect(src).not.toMatch(/<script|<image|href=|@import|url\(/i);
  });
  it("the primary logos carry the name and the descriptor", () => {
    for (const f of ["fireworks-logo.svg", "fireworks-logo-on-dark.svg"]) {
      const s = read(`public/${f}`);
      expect(s).toContain(">FireWorks<");
      expect(s).toContain(">INDONESIA FIRE INTELLIGENCE<");
    }
  });
  it("the monochrome variant uses one colour only", () => {
    const s = read("public/fireworks-mark-mono.svg");
    const colours = new Set([...s.matchAll(/(?:fill|stroke)="(#[0-9a-fA-F]{3,8}|[a-z]+)"/g)].map((m) => m[1]).filter((c) => c !== "none"));
    expect([...colours]).toEqual(["#000"]);
  });
  it("uses the product palette: orange heat accent on neutral / dark", () => {
    expect(read("public/favicon.svg")).toMatch(/#0b1118/);
    expect(read("public/favicon.svg")).toMatch(/#ff8a24/i);
    expect(read("public/fireworks-mark.svg")).toMatch(/#f5701a/i);
    expect(read("public/fireworks-logo-on-dark.svg")).toMatch(/#ff8a24/i);
  });
});
