"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

/** Fetch JSON from the API and optionally poll it. Polling pauses while the tab is hidden. */
export function useApi<T>(path: string | null, intervalMs?: number | ((data: T | null) => number | undefined)) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  // `loading` is derived: true until a response (or error) for the *current* path has arrived.
  const [settledPath, setSettledPath] = useState<string | null>(null);
  const loading = !!path && settledPath !== path;
  const dataRef = useRef<T | null>(null);
  const tick = useRef(0);

  const load = useCallback(async () => {
    if (!path) return;
    const my = ++tick.current;
    try {
      const d = await api.get<T>(path);
      if (my !== tick.current) return;
      dataRef.current = d;
      setData(d);
      setError(null);
    } catch (e) {
      if (my !== tick.current) return;
      setError((e as Error).message);
    } finally {
      if (my === tick.current) setSettledPath(path);
    }
  }, [path]);

  useEffect(() => {
    if (!path) return;
    // deferred (and cancelled on cleanup) so Strict Mode's double effect doesn't fire two requests
    const t = setTimeout(load, 0);
    return () => clearTimeout(t);
  }, [path, load]);

  useEffect(() => {
    if (!path || !intervalMs) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const schedule = () => {
      const ms = typeof intervalMs === "function" ? intervalMs(dataRef.current) : intervalMs;
      if (!ms || stopped) {
        timer = setTimeout(schedule, 3000);
        return;
      }
      timer = setTimeout(async () => {
        if (document.visibilityState === "visible") await load();
        schedule();
      }, ms);
    };
    schedule();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [path, intervalMs, load]);

  return { data, error, loading, reload: load, setData };
}

/** Current time in seconds, re-rendering every `ms` while `active` (keeps render pure). */
export function useNow(active: boolean, ms = 1000): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => setNow(Date.now() / 1000), ms);
    return () => clearInterval(id);
  }, [active, ms]);
  return now;
}

export function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}
