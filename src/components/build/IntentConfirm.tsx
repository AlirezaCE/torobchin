"use client";

import { useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import Badge from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import { buildHref, valuesFromRequest } from "@/lib/build-query";
import { fa } from "@/lib/fa";
import { formatMillions, toFaDigits } from "@/lib/format";
import type { Approximation, IntentParsed } from "@/lib/view-types";

// kept as a re-export for existing importers (HomeClient)
export type { IntentParsed };

export default function IntentConfirm({
  parsed,
  approximations = [],
  gameNames,
  tierNames = {},
  appNames = {},
  onEdit,
}: {
  parsed: IntentParsed;
  approximations?: Approximation[];
  gameNames: Record<string, string>; // game id -> Persian name (from the server)
  tierNames?: Record<string, string>; // tier id -> Persian name (for tier-* selections)
  appNames?: Record<string, string>; // app id -> Persian name
  onEdit: (p: IntentParsed) => void;
}) {
  const router = useRouter();
  const headingRef = useRef<HTMLHeadingElement>(null);
  // the confirmation just appeared: put keyboard / screen-reader focus on it
  useEffect(() => {
    headingRef.current?.focus();
  }, []);
  const apps = parsed.apps ?? [];

  const goWithApps = (over: { apps?: string[] }): void => {
    router.push(buildHref(valuesFromRequest({ ...parsed, ...over })));
  };

  // decision §13-1: bare «رندر» maps to CPU render — offer a one-tap switch
  const renderSwitchVisible = apps.includes("render-cpu") && !apps.includes("render-gpu");

  return (
    <div className="bg-surface rounded-lg p-4 mt-4">
      <h2 ref={headingRef} tabIndex={-1} className="text-sm font-bold text-ink mb-3 focus:outline-none">
        {fa.home.understood}
      </h2>
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <Badge variant="target">{formatMillions(parsed.budgetToman)}</Badge>
        {parsed.usage === "daily" && <Badge variant="target">{fa.home.usage.daily}</Badge>}
        {parsed.games.map((g) => (
          <Badge key={g} variant="target">{gameNames[g] ?? tierNames[g] ?? g}</Badge>
        ))}
        {apps.map((a) => (
          <Badge key={a} variant="estimated">{appNames[a] ?? a}</Badge>
        ))}
        {parsed.games.length > 0 && (
          <Badge variant="target">{parsed.resolution === "1080p" ? fa.home.res1080 : fa.home.res1440}</Badge>
        )}
        {parsed.targetFps !== null && (
          <Badge variant="target">{fa.home.targetChip(toFaDigits(parsed.targetFps))}</Badge>
        )}
        {(parsed.ramGb ?? (parsed.ram32 ? 32 : 0)) >= 32 && (
          <Badge variant="target">{fa.home.ram32}</Badge>
        )}
      </div>
      {approximations.length > 0 && (
        <div className="mb-4 flex flex-col gap-1">
          {approximations.map((a) => (
            <p key={`${a.gameId}-${a.title}`} className="text-[13px] text-muted leading-5">
              {fa.home.approxLine(a.title, tierNames[a.tier] ?? a.tier, a.source)}
            </p>
          ))}
        </div>
      )}
      {renderSwitchVisible && (
        <p className="mb-4">
          <Button variant="hollow" onClick={() => goWithApps({ apps: apps.map((a) => (a === "render-cpu" ? "render-gpu" : a)) })}>
            {fa.home.renderGpuSwitch}
          </Button>
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="primary" onClick={() => goWithApps({})}>
          {fa.home.confirm}
        </Button>
        <Button variant="neutral" onClick={() => onEdit(parsed)}>
          {fa.home.edit}
        </Button>
      </div>
      {parsed.mode === "upgrade" && (
        <p className="text-sm mt-3">
          <Link href="/upgrade" className="text-brand hover:underline">{fa.home.seemsUpgrade}</Link>
        </p>
      )}
    </div>
  );
}
