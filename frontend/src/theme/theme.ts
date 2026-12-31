export type ThemePreference = "dark" | "light" | "system";
export type ResolvedTheme = "dark" | "light";
export const STORAGE_KEY = "ifi-theme";

export function readPreference(): ThemePreference {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return v === "dark" || v === "light" ? v : "system";
  } catch {
    return "system";
  }
}

export function systemTheme(): ResolvedTheme {
  return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export const resolve = (p: ThemePreference): ResolvedTheme => (p === "system" ? systemTheme() : p);

export function applyTheme(t: ResolvedTheme) {
  document.documentElement.dataset.theme = t;
  document.documentElement.style.colorScheme = t;
}
