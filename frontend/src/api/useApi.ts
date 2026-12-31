import { useEffect, useState } from "react";

export type ApiState<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

/** GET `${path}?${query}`; aborts superseded requests so stale responses never overwrite newer filters. */
export function useApi<T>(path: string, query: string): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ status: "loading" });
  useEffect(() => {
    const ac = new AbortController();
    setState({ status: "loading" });
    fetch(`${path}?${query}`, { signal: ac.signal })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<T>;
      })
      .then((data) => {
        if (data === null || typeof data !== "object") throw new Error("Empty or invalid response from the server");
        return data;
      })
      .then((data) => setState({ status: "ready", data }))
      .catch((e: unknown) => {
        if (e instanceof Error && e.name === "AbortError") return;
        setState({ status: "error", message: e instanceof Error ? e.message : "Request failed" });
      });
    return () => ac.abort();
  }, [path, query]);
  return state;
}
