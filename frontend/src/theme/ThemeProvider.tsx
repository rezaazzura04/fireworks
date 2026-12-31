import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { applyTheme, readPreference, resolve, STORAGE_KEY, type ResolvedTheme, type ThemePreference } from "./theme";

interface Ctx {
  preference: ThemePreference;
  resolved: ResolvedTheme;
  setPreference: (p: ThemePreference) => void;
}
const ThemeContext = createContext<Ctx | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setPref] = useState<ThemePreference>(readPreference);
  const [resolved, setResolved] = useState<ResolvedTheme>(() => resolve(readPreference()));

  useEffect(() => {
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const update = () => {
      const r = resolve(preference);
      setResolved(r);
      applyTheme(r);
    };
    update();
    if (preference !== "system") return;
    mq.addEventListener("change", update); // System mode follows the OS live
    return () => mq.removeEventListener("change", update);
  }, [preference]);

  const setPreference = useCallback((p: ThemePreference) => {
    setPref(p);
    try {
      p === "system" ? localStorage.removeItem(STORAGE_KEY) : localStorage.setItem(STORAGE_KEY, p);
    } catch {
      /* storage unavailable: theme still works for this session */
    }
  }, []);

  const value = useMemo(() => ({ preference, resolved, setPreference }), [preference, resolved, setPreference]);
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): Ctx {
  const c = useContext(ThemeContext);
  if (!c) throw new Error("useTheme must be used inside ThemeProvider");
  return c;
}
