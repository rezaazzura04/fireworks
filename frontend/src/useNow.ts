import { useEffect, useState } from "react";

/** A local clock that ticks every `ms`. It re-renders the UI (ages, countdowns) WITHOUT any network request. */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(id);
  }, [ms]);
  return now;
}
