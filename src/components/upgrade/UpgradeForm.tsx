"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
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
import { fa } from "@/lib/fa";
import { useExplain } from "@/lib/use-explain";
import { isAbortError, useLatestRequest } from "@/lib/use-latest-request";
import type { MetaResponse, UpgradeResponse } from "@/lib/view-types";

export default function UpgradeForm({ meta }: { meta: MetaResponse | null }) {
  const router = useRouter();
  const sp = useSearchParams();
  const didInit = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const latest = useLatestRequest();

  const [form, setForm] = useState<UpgradeFormState>(DEFAULT_UPGRADE_STATE);
  const [result, setResult] = useState<UpgradeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  // explanations belong to the response on screen (keyed by its token): an
  // answer for an older search is dropped, and unmount aborts the call
  const { explanations, loading: explaining } = useExplain("upgrade", result?.explainToken);

  const update = useCallback((patch: Partial<UpgradeFormState>) => setForm((f) => ({ ...f, ...patch })), []);

  const submit = useCallback(
    async (state: UpgradeFormState): Promise<void> => {
      const ticket = latest.start(); // aborts the previous search, if any
      setLoading(true);
      setError(false);
      router.replace(`/upgrade?${upgradeQuery(state)}`, { scroll: false });
      try {
        const res = await fetch("/api/upgrade", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(upgradeRequest(state)),
          signal: ticket.signal,
        });
        if (!res.ok) throw new Error("upgrade");
        const data = (await res.json()) as UpgradeResponse;
        if (!ticket.isLatest()) return;
        setResult(data);
        // move focus to the new results (after they render)
        requestAnimationFrame(() => headingRef.current?.focus({ preventScroll: false }));
      } catch (err) {
        if (isAbortError(err) || !ticket.isLatest()) return;
        setError(true);
      } finally {
        if (ticket.isLatest()) setLoading(false);
      }
    },
    [router, latest],
  );

  // Prefill from URL query; auto-submit when all required params are present.
  useEffect(() => {
    if (didInit.current) return;
    didInit.current = true;
    const { state, complete } = parseUpgradeQuery(sp);
    setForm(state);
    if (complete) void submit(state);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="flex flex-col gap-4">
      <UpgradeCurrentSystem meta={meta} form={form} update={update} />
      <UpgradeWants
        meta={meta}
        form={form}
        update={update}
        loading={loading}
        error={error}
        onSubmit={() => void submit(form)}
      />
      {/* announces progress / arrival of results to screen readers */}
      <p role="status" aria-live="polite" className="sr-only">
        {loading ? fa.common.loading : error ? fa.common.error : result ? fa.upgrade.currentStatus : ""}
      </p>
      {result && (
        <UpgradeResults result={result} explanations={explanations} explaining={explaining} headingRef={headingRef} />
      )}
    </div>
  );
}
