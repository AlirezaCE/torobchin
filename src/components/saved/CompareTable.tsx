"use client";

import { Fragment, type ReactNode } from "react";
import Badge, { type BadgeVariant } from "@/components/ui/Badge";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import { faSaved } from "@/lib/fa/saved";
import { relativeTimeFa } from "@/lib/format";
import { compareRows, type CompareRow, type SavedBuild, type TodayColumn } from "@/lib/saved-builds";

const CARD_VARIANT: Record<string, BadgeVariant> = { value: "value", best: "best", stretch: "stretch", target: "target" };

/** One column of the table: a build, or the reason that build could not be loaded. */
export type CompareColumn =
  | {
      kind: "build";
      build: SavedBuild;
      /** show «ذخیره: …» under the title (saved builds; not for /compare links) */
      showSaved?: boolean;
      /** «باز کردن» link under the title */
      open?: { href: string; label: string; ariaLabel?: string };
    }
  | {
      kind: "error";
      id: string;
      label: string;
      message: string;
      /** e.g. «ساخت دوباره بدون قطعه‌های ثابت» */
      action?: { href: string; label: string };
    };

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

const colId = (c: CompareColumn): string => (c.kind === "build" ? c.build.id : c.id);

/** Side-by-side table of 2–3 builds. Phones: horizontal scroll with a sticky
 *  first column. The cheapest price per row is bold + «کمترین». A column that
 *  failed to load shows its error instead of numbers. */
export default function CompareTable({
  columns,
  today,
  onClose,
  actions,
  title = faSaved.compareTitle,
}: {
  columns: CompareColumn[];
  /** the «قیمت امروز» row (saved builds re-priced today) */
  today?: TodayColumn[];
  onClose?: () => void;
  /** extra buttons next to the title (e.g. «کپی لینک مقایسه») */
  actions?: ReactNode;
  title?: string;
}) {
  const rows = compareRows(
    columns.map((c) => (c.kind === "build" ? c.build : null)),
    today,
  );
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <h2 id="compare-title" tabIndex={-1} className="text-base font-bold text-ink outline-none">
          {title}
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {actions}
          {onClose && (
            <Button variant="neutral" onClick={onClose}>
              {faSaved.compareClose}
            </Button>
          )}
        </div>
      </div>
      <p className="text-[13px] text-muted mb-2 md:hidden">{faSaved.compareScrollHint}</p>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-labelledby="compare-title">
        <table className="w-full min-w-[520px] text-sm border-separate border-spacing-0">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th scope="col" className={`${STICKY} bg-surface w-28 md:w-36 p-2 text-start align-bottom text-[13px] font-normal text-muted`}>
                {faSaved.compareCorner}
              </th>
              {columns.map((c) => (
                <th key={colId(c)} scope="col" className="p-2 text-start align-top font-normal min-w-40">
                  {c.kind === "build" ? (
                    <div className="flex flex-col gap-1">
                      <span>
                        <Badge variant={CARD_VARIANT[c.build.badge] ?? "neutral"}>{c.build.title}</Badge>
                      </span>
                      <span className="text-[13px] font-bold text-ink leading-5">{c.build.summary}</span>
                      {c.showSaved !== false && (
                        <time dateTime={c.build.savedAt} className="text-[13px] text-muted">
                          {faSaved.savedAgo(relativeTimeFa(new Date(c.build.savedAt)))}
                        </time>
                      )}
                      {c.open && (
                        <span>
                          <Button variant="outline" href={c.open.href} ariaLabel={c.open.ariaLabel}>
                            {c.open.label}
                          </Button>
                        </span>
                      )}
                    </div>
                  ) : (
                    <div className="flex flex-col gap-1">
                      <span className="text-[13px] font-bold text-ink leading-5">{c.label}</span>
                      <span role="alert" className="text-[13px] leading-5 text-danger-ink">
                        {c.message}
                      </span>
                      {c.action && (
                        <span>
                          <Button variant="outline" href={c.action.href}>
                            {c.action.label}
                          </Button>
                        </span>
                      )}
                    </div>
                  )}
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
                      <td colSpan={columns.length} className="bg-subtle" />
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
                          key={colId(columns[i])}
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
