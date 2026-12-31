// Guards the MapLibre 6 worker wiring in src/main.tsx. main.tsx cannot be imported in a test (it mounts the
// app on import) and real maplibre-gl needs `window`, so these checks read files instead. They fail when a
// maplibre-gl upgrade renames the worker file or drops setWorkerUrl, or when main.tsx loses the wiring.
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const maplibre = (file: string) => resolve(__dirname, "../../node_modules/maplibre-gl", file);
const mainSource = () => readFileSync(resolve(__dirname, "../main.tsx"), "utf8");

describe("MapLibre worker wiring", () => {
  it("ships the standalone worker file that main.tsx imports", () => {
    expect(existsSync(maplibre("dist/maplibre-gl-worker.mjs"))).toBe(true);
  });

  it("exports setWorkerUrl from the installed maplibre-gl", () => {
    const types = readFileSync(maplibre("dist/maplibre-gl.d.ts"), "utf8");
    expect(types).toMatch(/declare function setWorkerUrl\(value: string\): void;/);
    expect(types).toMatch(/export \{[^}]*\bsetWorkerUrl\b[^}]*\};/);
  });

  it("main.tsx registers the worker URL before the app mounts", () => {
    const src = mainSource();
    expect(src).toContain('from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url"');
    const wired = src.indexOf("setWorkerUrl(");
    const mounted = src.indexOf("createRoot(");
    expect(wired).toBeGreaterThan(-1);
    expect(mounted).toBeGreaterThan(wired);
  });
});
