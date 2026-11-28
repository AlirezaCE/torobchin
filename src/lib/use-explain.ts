"use client";

import { useEffect, useState } from "react";

export type ExplainMethod = "llm" | "template";
export type ExplainMap = Record<string, { text: string; method: ExplainMethod }>;

type Entry = {
  controller: AbortController;
  promise: Promise<ExplainMap>;
  subscribers: number;
  abortTimer: ReturnType<typeof setTimeout> | null;
};

// One POST /api/explain per (kind, token), shared by every mounted user.
// React StrictMode mounts, unmounts and re-mounts effects in dev: the re-mount
// re-joins the running request instead of starting a second LLM call. A real
// unmount (nobody re-joins before the next task) aborts the request.
const inflight = new Map<string, Entry>();
// finished answers (small LRU) so returning to a page does not call the LLM again
const done = new Map<string, ExplainMap>();
const DONE_MAX = 20;

const EMPTY: ExplainMap = {};

async function requestExplain(kind: string, token: string, signal: AbortSignal): Promise<ExplainMap> {
  const r = await fetch("/api/explain", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind, token }),
    signal,
  });
  if (!r.ok) throw new Error(`explain ${r.status}`);
  const data = (await r.json()) as { cards?: { id: string; text: string }[]; method?: ExplainMethod };
  const map: ExplainMap = {};
  // only LLM texts replace the template texts already on the cards
  if (data.method === "llm" && Array.isArray(data.cards)) {
    for (const c of data.cards) map[c.id] = { text: c.text, method: "llm" };
  }
  return map;
}

function acquire(key: string, kind: string, token: string): Entry {
  let entry = inflight.get(key);
  if (!entry) {
    const controller = new AbortController();
    const created: Entry = {
      controller,
      promise: requestExplain(kind, token, controller.signal).then((map) => {
        done.set(key, map);
        if (done.size > DONE_MAX) {
          const oldest = done.keys().next().value;
          if (oldest !== undefined) done.delete(oldest);
        }
        return map;
      }),
      subscribers: 0,
      abortTimer: null,
    };
    // drop the entry once settled; `done` keeps successful answers
    created.promise.then(
      () => inflight.delete(key),
      () => inflight.delete(key),
    );
    inflight.set(key, created);
    entry = created;
  }
  if (entry.abortTimer !== null) {
    clearTimeout(entry.abortTimer);
    entry.abortTimer = null;
  }
  entry.subscribers += 1;
  return entry;
}

function release(key: string, entry: Entry): void {
  entry.subscribers -= 1;
  if (entry.subscribers > 0) return;
  entry.abortTimer = setTimeout(() => {
    if (entry.subscribers === 0) {
      entry.controller.abort();
      if (inflight.get(key) === entry) inflight.delete(key);
    }
  }, 0);
}

/** AI explanations for a build/upgrade response. `token` = the response's
 *  explainToken (null/undefined = nothing to explain). Answers for an older
 *  token are ignored, so a slow reply never lands on newer results.
 *  If the call fails the cards keep their template texts. */
export function useExplain(
  kind: "build" | "upgrade",
  token: string | null | undefined,
): { explanations: ExplainMap; loading: boolean } {
  const key = token ? `${kind}:${token}` : null;
  const [settled, setSettled] = useState<{ key: string; map: ExplainMap } | null>(null);

  useEffect(() => {
    if (!key || !token) return;
    const cached = done.get(key);
    if (cached) {
      setSettled({ key, map: cached });
      return;
    }
    let alive = true;
    const entry = acquire(key, kind, token);
    entry.promise.then(
      (map) => {
        if (alive) setSettled({ key, map });
      },
      () => {
        if (alive) setSettled({ key, map: EMPTY }); // keep template texts
      },
    );
    return () => {
      alive = false;
      release(key, entry);
    };
  }, [key, kind, token]);

  const current = settled !== null && settled.key === key;
  return { explanations: current ? settled.map : EMPTY, loading: key !== null && !current };
}
