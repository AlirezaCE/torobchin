import Button from "@/components/ui/Button";
import { faAdmin } from "@/lib/fa/admin";
import { formatNumberFa, toFaDigits } from "@/lib/format";
import {
  RUNS_PAGE_SIZE,
  coveragePercent,
  exitLabel,
  formatDuration,
  formatPriceAge,
  formatTehran,
  pageOffsets,
  triggerLabel,
  type PriceHealth,
  type PriceRunsPage,
} from "@/lib/price-runs";

const t = faAdmin.prices;

const runsHref = (offset: number): string => `/admin${offset > 0 ? `?runs=${offset}` : ""}#price-runs`;

/** «به‌روزرسانی قیمت‌ها»: price coverage, the age of the oldest valid price and
 *  the latest torob_prices runs. `health` / `runs` are null when their fetch
 *  failed (the section then says so instead of failing the whole admin page). */
export default function PriceRunsSection({
  health,
  runs,
}: {
  health: PriceHealth | null;
  runs: PriceRunsPage | null;
}) {
  const pct = health ? coveragePercent(health.coverage) : 0;
  const nav = runs ? pageOffsets(runs.offset, RUNS_PAGE_SIZE, runs.total) : { newer: null, older: null };
  return (
    <section id="price-runs" className="mt-8 scroll-mt-4" aria-labelledby="price-runs-title">
      <h2 id="price-runs-title" className="text-lg font-bold text-ink mb-3">
        {t.title}
      </h2>

      {health ? (
        <div
          className={`rounded-lg p-4 mb-4 flex flex-col gap-2 ${health.coverageLow ? "bg-warn-bg text-warn-ink" : "bg-surface text-ink"}`}
        >
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2 text-sm">
            <div>
              <dt className={health.coverageLow ? "text-warn-ink" : "text-muted"}>{t.coverage}</dt>
              <dd className="font-bold">
                {t.coverageValue(formatNumberFa(health.pricedProducts), formatNumberFa(health.totalProducts), toFaDigits(pct))}
              </dd>
            </div>
            <div>
              <dt className={health.coverageLow ? "text-warn-ink" : "text-muted"}>{t.oldest}</dt>
              <dd className="font-bold">{formatPriceAge(health.oldestValidPriceAgeHours)}</dd>
            </div>
          </dl>
          <div
            role="progressbar"
            aria-label={t.coverage}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct}
            className="h-1.5 rounded-full bg-subtle overflow-hidden"
          >
            <div className={`h-full rounded-full ${health.coverageLow ? "bg-warn" : "bg-ok"}`} style={{ width: `${pct}%` }} />
          </div>
          {health.coverageLow && (
            <p role="status" className="text-sm font-bold">
              {t.coverageLow}
            </p>
          )}
        </div>
      ) : (
        <p role="alert" className="text-sm text-danger-ink mb-4">
          {t.healthError}
        </p>
      )}

      <h3 className="text-base font-bold text-ink mb-2">{t.runsTitle}</h3>
      {runs === null ? (
        <p role="alert" className="text-sm text-danger-ink">
          {t.runsError}
        </p>
      ) : runs.rows.length === 0 ? (
        <div className="bg-surface rounded-lg p-6 text-sm text-muted">{t.runsEmpty}</div>
      ) : (
        <div className="bg-surface rounded-lg p-2">
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-labelledby="price-runs-title">
            <table className="w-full min-w-[640px] text-sm border-separate border-spacing-0">
              <caption className="sr-only">{t.runsTitle}</caption>
              <thead>
                <tr className="text-[13px] text-muted">
                  {[t.cols.start, t.cols.duration, t.cols.trigger, t.cols.searches, t.cols.failed, t.cols.created, t.cols.updated, t.cols.exit].map((c) => (
                    <th key={c} scope="col" className="p-2 text-start font-normal border-b border-divider whitespace-nowrap">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {runs.rows.map((r) => {
                  const bad = r.exitCode !== null && r.exitCode !== 0;
                  return (
                    <tr key={r.id} className="align-top">
                      <td className="p-2 border-b border-divider text-ink whitespace-nowrap">
                        <time dateTime={r.startedAt}>{formatTehran(r.startedAt)}</time>
                        {r.note && (
                          <span className="block max-w-56 truncate text-[13px] text-muted" dir="auto" title={r.note}>
                            {r.note}
                          </span>
                        )}
                      </td>
                      <td className="p-2 border-b border-divider text-ink whitespace-nowrap">
                        {formatDuration(r.startedAt, r.finishedAt, r.running)}
                      </td>
                      <td className="p-2 border-b border-divider text-ink whitespace-nowrap">{triggerLabel(r.trigger)}</td>
                      <td className="p-2 border-b border-divider text-ink">{toFaDigits(r.searches)}</td>
                      <td className={`p-2 border-b border-divider ${r.failed > 0 ? "text-warn-ink font-bold" : "text-ink"}`}>
                        {toFaDigits(r.failed)}
                      </td>
                      <td className="p-2 border-b border-divider text-ink">{toFaDigits(r.created)}</td>
                      <td className="p-2 border-b border-divider text-ink">{toFaDigits(r.updated)}</td>
                      <td className={`p-2 border-b border-divider whitespace-nowrap ${bad ? "text-danger-ink font-bold" : "text-ink"}`}>
                        {exitLabel(r)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <nav className="flex items-center justify-between gap-3 p-2" aria-label={t.runsTitle}>
            {nav.newer !== null ? (
              <Button variant="neutral" href={runsHref(nav.newer)}>
                {t.newer}
              </Button>
            ) : (
              <Button variant="neutral" disabled>
                {t.newer}
              </Button>
            )}
            <span className="text-[13px] text-muted">
              {t.pageOf(toFaDigits(runs.offset + 1), toFaDigits(runs.offset + runs.rows.length), toFaDigits(runs.total))}
            </span>
            {nav.older !== null ? (
              <Button variant="neutral" href={runsHref(nav.older)}>
                {t.older}
              </Button>
            ) : (
              <Button variant="neutral" disabled>
                {t.older}
              </Button>
            )}
          </nav>
        </div>
      )}
    </section>
  );
}
