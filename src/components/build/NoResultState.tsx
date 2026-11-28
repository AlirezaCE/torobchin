import { SearchX } from "lucide-react";
import Button from "@/components/ui/Button";
import { buildHref, homeHref, type FormValues } from "@/lib/build-query";
import { faBuild } from "@/lib/fa/build";
import { formatMillions, toFaDigits } from "@/lib/format";

/** Empty state of /build when nothing fits the budget: what happened, the
 *  cheapest possible build, ONE primary action (build with that budget) and a
 *  secondary way back to change the games / apps / filters. */
export default function NoResultState({
  cheapestTotal,
  values,
}: {
  cheapestTotal: number | null;
  values: FormValues;
}) {
  const cheapestM = cheapestTotal !== null ? Math.ceil(cheapestTotal / 1_000_000) : null;
  const changeLabel =
    values.usage === "work" ? faBuild.changeApps : values.usage === "gaming" ? faBuild.changeGames : faBuild.changeSelection;
  return (
    <section className="bg-surface rounded-lg px-6 py-10 flex flex-col items-center text-center gap-3" aria-labelledby="no-result-title">
      <span className="w-14 h-14 rounded-full bg-subtle text-muted flex items-center justify-center" aria-hidden="true">
        <SearchX size={28} />
      </span>
      <h2 id="no-result-title" className="text-lg font-bold text-ink">
        {faBuild.noResultTitle}
      </h2>
      <p className="text-sm text-muted leading-6 max-w-md">
        {cheapestTotal !== null ? faBuild.noResultCheapest(formatMillions(cheapestTotal)) : faBuild.noResultNone}
      </p>
      <div className="flex flex-wrap justify-center gap-2 mt-2">
        {cheapestM !== null && (
          <Button variant="primary" href={buildHref({ ...values, budgetM: cheapestM })}>
            {faBuild.buildWith(toFaDigits(cheapestM))}
          </Button>
        )}
        <Button variant="neutral" href={homeHref(values)}>
          {changeLabel}
        </Button>
      </div>
    </section>
  );
}
