/** Single source of the product identity shown to users. Technical identifiers (package name, API paths, tables, source ids, the "ifi-theme" storage key) are deliberately NOT derived from these. */
export const BRAND = {
  name: "FireWorks",
  descriptor: "Indonesia Fire Intelligence",
  tagline: "See the Heat. Understand the Risk.",
} as const;

/** Flame silhouette of the mark (viewBox 0 0 64 64). Kept identical to public/fireworks-mark.svg. */
export const FLAME_PATH =
  "M32 15.5C32 15.5 43 24.5 43 34.5C43 41 38.2 46 32 46C25.8 46 21 41 21 34.5C21 29.5 24 26 26.5 23.5C27 27 28.8 28.8 30.6 28.8C30.4 24.2 30.9 19.5 32 15.5Z";
