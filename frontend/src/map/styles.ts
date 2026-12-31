export const STYLE_URL = {
  dark: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
  light: "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
} as const;
/** Used only when the hosted basemap cannot be loaded (offline / blocked): hotspots still render. */
export const blankStyle = (theme: "dark" | "light") => ({
  version: 8 as const, sources: {},
  layers: [{ id: "bg", type: "background" as const, paint: { "background-color": theme === "dark" ? "#0b1118" : "#dfe6ec" } }],
});
export const INDONESIA_BOUNDS: [[number, number], [number, number]] = [[94.5, -11.5], [141.5, 6.5]];
