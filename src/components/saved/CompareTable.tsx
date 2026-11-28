"use client";

import { Fragment } from "react";
import Badge, { type BadgeVariant } from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { faSaved } from "@/lib/fa/saved";
import { relativeTimeFa } from "@/lib/format";
import { compareRows, type CompareRow, type SavedBuild } from "@/lib/saved-builds";

const CARD_VARIANT: Record<string, BadgeVariant> = { value: "value", best: "best", stretch: "stretch", target: "target" };

/** Group heading shown before the first row of a group. */
function groupLabel(row: CompareRow, prev: CompareRow | undefined): string | null {
  const g = (r: CompareRow | undefined) => (r?.group === "game" || r?.group === "app" ? "workload" : r?.group);
  if (g(row) === g(prev)) return null;
  if (g(row) === "workload") return faSaved.groupWorkload;
  if (row.group === "part") return faSaved.groupParts;
  return null;
}

// first column: sticky on the start (right) edge while the table scrolls sideways
const STICKY = "sticky start-0 z-10 border-e border-divider";

/** Side-by-side table of 2–3 saved builds. Phones: horizontal scroll with a
 *  sticky first column. The cheapest price per row is bold + «کمترین». */
export default function CompareTable({ builds, onClose }: { builds: SavedBuild[]; onClose: () => void }) {
  const rows = compareRows(builds);
  return (
    <Card>
      <div className="flex items-center justify-between gap-3 mb-3">
        <h2 id="compare-title" tabIndex={-1} className="text-base font-bold text-ink outline-none">
          {faSaved.compareTitle}
        </h2>
        <Button variant="neutral" onClick={onClose}>
          {faSaved.compareClose}
        </Button>
      </div>
      <p className="text-[13px] text-muted mb-2 md:hidden">{faSaved.compareScrollHint}</p>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-labelledby="compare-title">
        <table className="w-full min-w-[520px] text-sm border-separate border-spacing-0">
          <caption className="sr-only">{faSaved.compareTitle}</caption>
          <thead>
            <tr>
              <th scope="col" className={`${STICKY} bg-surface w-28 md:w-36 p-2 text-start align-bottom text-[13px] font-normal text-muted`}>
                {faSaved.compareCorner}
              </th>
              {builds.map((b) => (
                <th key={b.id} scope="col" className="p-2 text-start align-top font-normal min-w-40">
                  <div className="flex flex-col gap-1">
                    <span>
                      <Badge variant={CARD_VARIANT[b.badge] ?? "neutral"}>{b.title}</Badge>
                    </span>
                    <span className="text-[13px] font-bold text-ink leading-5">{b.summary}</span>
                    <time dateTime={b.savedAt} className="text-[13px] text-muted">
                      {faSaved.savedAgo(relativeTimeFa(new Date(b.savedAt)))}
                    </time>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, ri) => {
              const group = groupLabel(row, rows[ri - 1]);
              return (
                <Fragment key={row.key}>
                  {group && (
                    <tr>
                      <th scope="colgroup" className={`${STICKY} bg-subtle px-2 py-1.5 text-start text-[13px] font-bold text-muted`}>
                        {group}
                      </th>
                      <td colSpan={builds.length} className="bg-subtle" />
                    </tr>
                  )}
                  <tr>
                    <th
                      scope="row"
                      className={`${STICKY} bg-surface p-2 text-start align-top font-normal text-muted border-b border-divider`}
                    >
                      {row.label}
                    </th>
                    {row.cells.map((cell, i) => {
                      const low = row.lowest.includes(i);
                      return (
                        <td
                          key={builds[i]?.id ?? i}
                          className={`p-2 align-top border-b border-divider ${low ? "bg-ok-bg" : ""}`}
                        >
                          {cell === null ? (
                            <span className="text-muted">{faSaved.missing}</span>
                          ) : (
                            <div className="flex flex-col gap-0.5 min-w-0">
                              <span className="flex flex-wrap items-center gap-1.5">
                                <span className={low ? "font-bold text-ok-ink" : row.group === "total" ? "font-bold text-ink" : "text-ink"}>
                                  {cell.latin ? <bdi>{cell.text}</bdi> : cell.text}
                                </span>
                                {low && <Badge variant="cheapest">{faSaved.lowest}</Badge>}
                              </span>
                              {cell.sub && (
                                <span className="text-[13px] text-muted line-clamp-2 max-w-56" dir="auto" title={cell.sub}>
                                  {cell.sub}
                                </span>
                              )}
                            </div>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
