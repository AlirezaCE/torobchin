"use client";

// Re-prices saved builds through POST /api/build/custom (F2). The build
// endpoints are rate-limited (40/min per IP), so: strictly one request at a
// time, at most AUTO_REPRICE_MAX builds without a click (the rest on the
// «بررسی قیمت امروز» button), results cached in sessionStorage for 10 minutes,
// everything aborted on unmount, a 429 stops the queue quietly.
import { useCallback, useEffect, useRef, useState } from "react";
import { ClientApiError, fetchCustomBuild } from "@/lib/api-client";
import {
  AUTO_REPRICE_MAX,
  REPRICE_CACHE_KEY,
  needsCheck,
  parseRepriceCache,
  putRepriceCache,
  repriceInputOf,
  type RepriceResult,
} from "@/lib/reprice";
import type { SavedBuild } from "@/lib/saved-builds";

export type RepriceState = "loading" | "rate-limited" | "failed";

function readCache(): Record<string, RepriceResult> {
  try {
    return parseRepriceCache(window.sessionStorage.getItem(REPRICE_CACHE_KEY));
  } catch {
    return {};
  }
}

function writeCache(id: string, result: RepriceResult): void {
  try {
    window.sessionStorage.setItem(
      REPRICE_CACHE_KEY,
      putRepriceCache(window.sessionStorage.getItem(REPRICE_CACHE_KEY), id, result),
    );
  } catch {
    // storage blocked / full: the result just is not cached
  }
}

export function useReprice(builds: SavedBuild[], enabled: boolean) {
  const [results, setResults] = useState<Record<string, RepriceResult>>({});
  const [states, setStates] = useState<Record<string, RepriceState>>({});
  const ctrl = useRef<AbortController | null>(null);
  // the effect below must not restart when only the list's identity changes
  const key = builds.map((b) => b.id).join("|");
  const latest = useRef(builds);
  const latestResults = useRef(results);
  useEffect(() => {
    latest.current = builds;
    latestResults.current = results;
  });

  const run = useCallback(async (targets: SavedBuild[]): Promise<void> => {
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setStates((s) => ({ ...s, ...Object.fromEntries(targets.map((t) => [t.id, "loading" as const])) }));
    for (let i = 0; i < targets.length; i++) {
      const build = targets[i];
      const input = repriceInputOf(build);
      if (!input) continue;
      try {
        const res = await fetchCustomBuild(input.request, input.parts, c.signal);
        const result: RepriceResult = { kind: "ok", at: Date.now(), totalToman: res.card.totalToman };
        writeCache(build.id, result);
        setResults((r) => ({ ...r, [build.id]: result }));
        setStates((s) => omit(s, build.id));
      } catch (err) {
        if (c.signal.aborted) return;
        if (err instanceof ClientApiError && err.status === 400) {
          const result: RepriceResult = { kind: "gone", at: Date.now(), reason: err.reason, part: err.part };
          writeCache(build.id, result);
          setResults((r) => ({ ...r, [build.id]: result }));
          setStates((s) => omit(s, build.id));
        } else if (err instanceof ClientApiError && err.status === 429) {
          // quiet: this and the rest wait for the button
          const rest = targets.slice(i).map((t) => t.id);
          setStates((s) => ({ ...s, ...Object.fromEntries(rest.map((id) => [id, "rate-limited" as const])) }));
          return;
        } else {
          setStates((s) => ({ ...s, [build.id]: "failed" }));
        }
      }
    }
  }, []);

  // on mount / when the saved list changes: cached results first, then the
  // first AUTO_REPRICE_MAX builds that still need a price
  useEffect(() => {
    if (!enabled) return;
    const cached = readCache();
    setResults((r) => ({ ...cached, ...r }));
    const todo = needsCheck(latest.current, { ...cached }).slice(0, AUTO_REPRICE_MAX);
    if (todo.length > 0) void run(todo);
    return () => ctrl.current?.abort();
  }, [enabled, key, run]);

  const remaining = needsCheck(builds, results).filter((b) => states[b.id] !== "loading");
  const loading = builds.some((b) => states[b.id] === "loading");

  /** the «بررسی قیمت امروز» button: every build without a fresh result */
  const checkAll = useCallback((): void => {
    const todo = needsCheck(latest.current, { ...readCache(), ...latestResults.current });
    if (todo.length > 0) void run(todo);
  }, [run]);

  return { results, states, remaining: remaining.length, loading, checkAll };
}

function omit<T>(obj: Record<string, T>, id: string): Record<string, T> {
  const next = { ...obj };
  delete next[id];
  return next;
}
