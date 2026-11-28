"use client";

import { useId, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { ChevronDown } from "lucide-react";
import SegmentedControl from "@/components/ui/SegmentedControl";
import Spinner from "@/components/ui/Spinner";
import { buildHref, type FormValues, type RamGb } from "@/lib/build-query";
import { faBuild } from "@/lib/fa/build";
import { faCommon } from "@/lib/fa/common";
import { faHome } from "@/lib/fa/home";
import { toFaDigits } from "@/lib/format";
import type { BuildFilterOptions, Res } from "@/lib/view-types";

// Results-page filters: RAM / monitor quality / frame goal. The server decides
// which options a selection allows (BuildResponse.filters) — only those are
// shown. Changing one reloads /build with the new URL.
// The groups are rendered ONCE. md+: sticky ~240px sidebar on the start
// (right) side, always open. Phones: the same panel collapses under a
// «فیلترها» toggle (CSS decides which header is shown).
export default function BuildFilters({
  filters,
  values,
}: {
  filters: BuildFilterOptions;
  values: FormValues; // the effective request (server-normalised)
}) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [open, setOpen] = useState(false);
  const uid = useId();
  const panelId = `${uid}-panel`;

  const go = (over: Partial<FormValues>): void => {
    startTransition(() => {
      router.push(buildHref({ ...values, ...over }), { scroll: false });
    });
  };

  const lowestRam = filters.ram[0] ?? 16;

  return (
    <aside aria-label={faBuild.filters.title} className="md:sticky md:top-4 bg-surface rounded-lg print:hidden">
      {/* phones: toggle; md+: plain title */}
      <button
        type="button"
        className="md:hidden w-full flex items-center justify-between px-4 py-3 text-sm font-bold text-ink"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{faBuild.filters.title}</span>
        <ChevronDown size={18} className={`transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true" />
      </button>
      <p className="hidden md:block px-4 pt-4 text-base font-bold text-ink">{faBuild.filters.title}</p>

      <div id={panelId} className={`${open ? "flex" : "hidden"} md:flex flex-col gap-4 px-4 pb-4 md:pt-3`}>
        <div>
          <p id={`${uid}-ram`} className="text-sm font-bold text-ink mb-1.5">{faBuild.filters.ram}</p>
          <SegmentedControl
            labelledBy={`${uid}-ram`}
            value={values.ram}
            disabled={isPending}
            onChange={(r) => go({ ram: r as RamGb })}
            options={filters.ram.map((r) => ({ value: r, label: faBuild.filters.ramShort(toFaDigits(r)) }))}
          />
          {lowestRam > 16 && (
            <p className="text-[13px] text-muted leading-5 mt-1.5">{faBuild.filters.ramNeed(toFaDigits(lowestRam))}</p>
          )}
        </div>

        {filters.res.length > 0 && (
          <div>
            <p id={`${uid}-res`} className="text-sm font-bold text-ink mb-1.5">{faBuild.filters.res}</p>
            <SegmentedControl<Res>
              labelledBy={`${uid}-res`}
              value={values.res}
              disabled={isPending}
              onChange={(r) => go({ res: r })}
              options={filters.res.map((r) => ({
                value: r,
                title: r === "1080p" ? faHome.res1080 : faHome.res1440,
                label: (
                  <span className="flex flex-col items-center">
                    <span dir="ltr">{r}</span>
                    <span className="text-[13px] font-normal opacity-80">
                      {r === "1080p" ? faBuild.filters.res1080Name : faBuild.filters.res1440Name}
                    </span>
                  </span>
                ),
              }))}
            />
          </div>
        )}

        {filters.target.length > 0 && (
          <div>
            <p id={`${uid}-target`} className="text-sm font-bold text-ink mb-1.5">{faBuild.filters.targetFps}</p>
            <SegmentedControl
              labelledBy={`${uid}-target`}
              value={values.target}
              disabled={isPending}
              onChange={(t) => go({ target: t })}
              options={filters.target.map((t) => ({
                value: t,
                label: t === 0 ? faBuild.filters.noTargetShort : toFaDigits(t),
                title: t === 0 ? faHome.noTarget : faHome.targetChip(toFaDigits(t)),
              }))}
            />
          </div>
        )}

        {isPending && (
          <div className="flex items-center gap-2 text-[13px] text-muted" aria-live="polite">
            <Spinner />
            <span>{faCommon.loading}</span>
          </div>
        )}
      </div>
    </aside>
  );
}
