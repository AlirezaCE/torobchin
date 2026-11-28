"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { faHome } from "@/lib/fa/home";
import { lastSearchSummary } from "@/lib/last-search";
import type { FormValues } from "@/lib/build-query";
import { forgetLastSearch, useLastSearch } from "@/lib/use-last-search";

/** «آخرین جستجو: …» above the presets: one tap puts the last submitted form
 *  values back into the form, × forgets them. Nothing is rendered on the
 *  server or during hydration (the store's server snapshot is empty), so there
 *  is no hydration mismatch. */
export default function LastSearchChip({
  names,
  onRestore,
}: {
  names: Record<string, string>;
  onRestore: (values: FormValues) => void;
}) {
  const last = useLastSearch();
  const [announce, setAnnounce] = useState("");
  const summary = last ? lastSearchSummary(last, names) : "";
  return (
    <div className={last ? "mb-2 flex justify-center" : undefined}>
      {last && (
        <div
          role="group"
          aria-label={faHome.lastSearch.group}
          className="inline-flex max-w-full items-center rounded-2xl border border-line bg-surface min-h-[30px] pointer-coarse:min-h-11"
        >
          <button
            type="button"
            className="min-w-0 truncate ps-[10px] pe-2 py-[3px] text-[13px] font-bold text-ink rounded-s-2xl hover:bg-hover"
            aria-label={faHome.lastSearch.chipAria(summary)}
            onClick={() => {
              onRestore(last);
              setAnnounce(faHome.lastSearch.restored);
            }}
          >
            {faHome.lastSearch.chip(summary)}
          </button>
          <button
            type="button"
            className="shrink-0 self-stretch px-2 flex items-center text-muted hover:text-ink rounded-e-2xl hover:bg-hover"
            aria-label={faHome.lastSearch.dismissAria}
            onClick={() => forgetLastSearch()}
          >
            <X size={14} aria-hidden="true" />
          </button>
        </div>
      )}
      <span role="status" className="sr-only">
        {announce}
      </span>
    </div>
  );
}
