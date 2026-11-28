"use client";

import { useCallback, useEffect, useMemo, useRef } from "react";

/** One request "ticket": pass `signal` to fetch and check `isLatest()` before
 *  you set state, so an older, slower answer can never overwrite a newer one. */
export type RequestTicket = { signal: AbortSignal; isLatest: () => boolean };

/** Keeps only the newest request of a component alive: `start()` aborts the
 *  previous one, and unmounting aborts whatever is still running.
 *
 *    const latest = useLatestRequest();
 *    const t = latest.start();
 *    const r = await fetch(url, { signal: t.signal });
 *    if (!t.isLatest()) return;
 */
export function useLatestRequest(): { start: () => RequestTicket; abort: () => void } {
  const current = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      current.current?.abort();
      current.current = null;
    },
    [],
  );

  const start = useCallback((): RequestTicket => {
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    return {
      signal: controller.signal,
      isLatest: () => current.current === controller && !controller.signal.aborted,
    };
  }, []);

  const abort = useCallback((): void => {
    current.current?.abort();
    current.current = null;
  }, []);

  // stable identity: effects / callbacks may list it as a dependency without re-running on every render
  return useMemo(() => ({ start, abort }), [start, abort]);
}

/** True for the error fetch throws after its AbortSignal fired. */
export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException ? err.name === "AbortError" : err instanceof Error && err.name === "AbortError";
}
