"use client";

import { memo, type Ref } from "react";
import Badge from "@/components/ui/Badge";
import Card from "@/components/ui/Card";
import FpsBars from "@/components/build/FpsBars";
import DataStatusLine from "@/components/build/DataStatusLine";
import UpgradeResult from "./UpgradeResult";
import { faCategories, faLimiter } from "@/lib/fa/common";
import { faUpgrade } from "@/lib/fa/upgrade";
import type { ExplainMap } from "@/lib/use-explain";
import type { UpgradeResponse } from "@/lib/view-types";

function limiterPartLabel(limiter: string): string {
  if (limiter === "gpu") return faCategories.gpu;
  if (limiter === "cpu") return faCategories.cpu;
  return faLimiter.balancedPart;
}

/** Current-system status + the upgrade options. The heading takes focus when
 *  new results arrive (headingRef), so keyboard/screen-reader users land on them. */
function UpgradeResults({
  result,
  explanations,
  explaining,
  headingRef,
}: {
  result: UpgradeResponse;
  explanations: ExplainMap;
  explaining: boolean;
  headingRef?: Ref<HTMLHeadingElement>;
}) {
  const shopNames = result.results.flatMap((r) => r.parts.map((p) => p.shopName));
  return (
    <>
      <Card>
        <h2 ref={headingRef} tabIndex={-1} className="text-base font-bold text-ink mb-3 focus:outline-none">
          {faUpgrade.currentStatus}
        </h2>
        <div className="max-w-md">
          <FpsBars rows={result.current.perGame} />
        </div>
        <div className="flex items-center gap-3 mt-3">
          <Badge>{faLimiter[result.current.limiter] ?? result.current.limiter}</Badge>
          <p className="text-sm text-muted">
            {faUpgrade.currentLimiter(limiterPartLabel(result.current.limiter))}
          </p>
        </div>
      </Card>

      {result.results.length === 0 ? (
        <Card large>
          <p className="text-sm text-ink">{faUpgrade.noResult}</p>
        </Card>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {result.results.map((r) => (
            <UpgradeResult
              key={r.id}
              card={r}
              explanation={explanations[r.id]?.text}
              explanationMethod={explanations[r.id]?.method ?? "template"}
              explanationLoading={explaining}
            />
          ))}
        </div>
      )}
      <DataStatusLine dataStatus={result.dataStatus} shopNames={shopNames} />
    </>
  );
}

// props are stable between slider ticks: only a new search re-renders the results
export default memo(UpgradeResults);
