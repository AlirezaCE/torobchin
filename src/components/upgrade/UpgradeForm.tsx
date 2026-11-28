"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import UpgradeCurrentSystem from "./UpgradeCurrentSystem";
import UpgradeWants from "./UpgradeWants";
import UpgradeResults from "./UpgradeResults";
import {
  DEFAULT_UPGRADE_STATE,
  parseUpgradeQuery,
  upgradeQuery,
  upgradeRequest,
  type UpgradeFormState,
} from "./upgrade-query";
import { faCommon } from "@/lib/fa/common";
import { faUpgrade } from "@/lib/fa/upgrade";
import { useExplain } from "@/lib/use-explain";
import { isAbortError, useLatestRequest } from "@/lib/use-latest-request";
import type { MetaResponse, UpgradeResponse } from "@/lib/view-types";

export default function UpgradeForm({ meta }: { meta: MetaResponse | null }) {
  const sp = useSearchParams();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const latest = useLatestRequest();

  const [form, setForm] = useState<UpgradeFormState>(DEFAULT_UPGRADE_STATE);
  const [result, setResult] = useState<UpgradeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null); // the message to show
  // explanations belong to the response on screen (keyed by its token): an
  // answer for an older search is dropped, and unmount aborts the call
  const { explanations, loading: explaining } = useExplain("upgrade", result?.explainToken);
  // the query string (URL) the form + results currently stand for
  const handledKey = useRef<string | null>(null);
  const urlKey = sp.toString();

  const update = useCallback((patch: Partial<UpgradeFormState>) => setForm((f) => ({ ...f, ...patch })), []);

  /** POST /api/upgrade for `state`; the URL is not touched here */
  const search = useCallback(
    async (state: UpgradeFormState): Promise<void> => {
      const ticket = latest.start(); // aborts the previous search, if any
      setLoading(true);
      setError(null);
      try {
        const res = await fetch("/api/upgrade", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(upgradeRequest(state)),
          signal: ticket.signal,
        });
        if (!res.ok) {
          // the same status -> message mapping as the swap panel
          if (!ticket.isLatest()) return;
          setError(
            res.status === 429 ? faUpgrade.rateLimited : res.status === 400 || res.status === 422 ? faUpgrade.invalid : faCommon.error,
          );
          return;
        }
        const data = (await res.json()) as UpgradeResponse;
        if (!ticket.isLatest()) return;
        setResult(data);
        // move focus to the new results (after they render)
        requestAnimationFrame(() => headingRef.current?.focus({ preventScroll: false }));
      } catch (err) {
        if (isAbortError(err) || !ticket.isLatest()) return;
        setError(faCommon.error);
      } finally {
        if (ticket.isLatest()) setLoading(false);
      }
    },
    [latest],
  );

  /** the user pressed the button: write the search into the URL (a new history
   *  entry, so Back returns to the previous search) and run it */
  const submit = (state: UpgradeFormState): void => {
    const qs = upgradeQuery(state);
    handledKey.current = qs; // our own URL change: the effect below must not redo it
    // pushState (Next keeps usePathname/useSearchParams in sync with it): a new
    // history entry without router.push's RSC round trip, which would re-run
    // the server page for nothing. Back/Forward restore entries Next tagged.
    if (qs !== urlKey) window.history.pushState(null, "", `/upgrade?${qs}`);
    void search(state);
  };

  // Read the URL on load AND whenever it changes from outside (Back / Forward,
  // a link): refill the form and re-run the search when the URL is complete.
  useEffect(() => {
    if (handledKey.current === urlKey) return;
    handledKey.current = urlKey;
    const { state, complete } = parseUpgradeQuery(new URLSearchParams(urlKey));
    setForm(state);
    if (complete) {
      void search(state);
    } else {
      latest.abort();
      setResult(null);
      setLoading(false);
      setError(null);
    }
  }, [urlKey, search, latest]);

  return (
    <div className="flex flex-col gap-4">
      <UpgradeCurrentSystem
        meta={meta}
        cpu={form.cpu}
        gpu={form.gpu}
        ramType={form.ramType}
        ramGb={form.ramGb}
        psu={form.psu}
        caseGpu={form.caseGpu}
        update={update}
      />
      <UpgradeWants
        meta={meta}
        form={form}
        update={update}
        loading={loading}
        error={error}
        onSubmit={() => submit(form)}
      />
      {/* announces progress / arrival of results to screen readers */}
      <p role="status" aria-live="polite" className="sr-only">
        {loading ? faCommon.loading : error ? error : result ? faUpgrade.currentStatus : ""}
      </p>
      {result && (
        <UpgradeResults result={result} explanations={explanations} explaining={explaining} headingRef={headingRef} />
      )}
    </div>
  );
}
