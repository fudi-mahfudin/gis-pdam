import { useEffect, useState } from "react";

/** Loading, failed (null) or the value. */
export type Loaded<T> = { state: "loading" } | { state: "failed" } | { state: "done"; value: T };

/**
 * Runs `load` whenever `key` changes (or `enabled` turns on) and returns its latest result;
 * a slower answer for an earlier key never overwrites a newer one.
 */
export function useLoaded<T>(
  key: string,
  load: () => Promise<T | null>,
  enabled = true,
): Loaded<T> {
  const [result, setResult] = useState<{ key: string; loaded: Loaded<T> } | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let current = true;
    load().then(
      (value) => {
        if (current)
          setResult({ key, loaded: value ? { state: "done", value } : { state: "failed" } });
      },
      () => {
        if (current) setResult({ key, loaded: { state: "failed" } });
      },
    );
    return () => {
      current = false;
    };
    // `load` is derived from `key`: a new closure for the same key must not refetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reloads by key, not by closure
  }, [key, enabled]);
  return result?.key === key ? result.loaded : { state: "loading" };
}
