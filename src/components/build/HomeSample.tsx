import Link from "next/link";
import DataStatusLine from "./DataStatusLine";
import { CARD_DOT } from "./RecommendationCard";
import { buildHref, valuesFromRequest } from "@/lib/build-query";
import { faBuild } from "@/lib/fa/build";
import { faHome } from "@/lib/fa/home";
import { formatToman, toFaDigits } from "@/lib/format";
import { getSampleBuild } from "@/lib/home-sample";

/** One line under the form: where today's prices come from and how fresh they
 *  are (the data status of the sample build). Nothing when the API is down. */
export async function SampleFreshness() {
  const sample = await getSampleBuild();
  if (!sample) return null;
  return (
    <div className="max-w-[680px] mx-auto mt-3 text-center">
      <DataStatusLine
        dataStatus={sample.dataStatus}
        shopNames={sample.cards.flatMap((c) => c.parts.map((p) => p.shopName))}
      />
    </div>
  );
}

/** «نمونهٔ نتیجه»: the three recommendations of the sample build as compact
 *  cards, each opening the full /build page for the same request. */
export default async function HomeSample() {
  const sample = await getSampleBuild();
  if (!sample) return null;
  const href = buildHref(valuesFromRequest(sample.input));
  const cards = sample.cards.filter((c) => c.id !== "custom").slice(0, 3);
  if (cards.length === 0) return null;
  return (
    <section className="mb-10" aria-labelledby="home-sample-title">
      <h2 id="home-sample-title" className="text-base font-bold text-ink mb-1">{faHome.sampleTitle}</h2>
      <p className="text-sm text-muted leading-6 mb-3">{faHome.sampleLead}</p>
      <div className="grid md:grid-cols-3 gap-4">
        {cards.map((card) => {
          const name = faBuild.cardTitles[card.id] ?? card.id;
          const game = card.perGame[0];
          return (
            <Link
              key={card.id}
              href={href}
              aria-label={faHome.sampleOpen(name)}
              className="flex flex-col gap-1.5 bg-surface rounded-lg p-4 border-2 border-transparent hover:border-line"
            >
              <span className="flex items-center gap-2 text-base font-bold text-ink">
                <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${CARD_DOT[card.id] ?? "bg-muted"}`} aria-hidden="true" />
                {name}
              </span>
              <span className="text-xl font-bold text-ink">{formatToman(card.totalToman)}</span>
              {game && (
                <span className="text-sm text-ink">
                  {faHome.sampleFps(game.nameFa, toFaDigits(Math.round(game.fps)))}
                </span>
              )}
              {card.gpuName !== null && (
                <span className="text-[13px] leading-5 text-muted">
                  <bdi>{card.cpuName}</bdi> + <bdi>{card.gpuName}</bdi>
                </span>
              )}
            </Link>
          );
        })}
      </div>
    </section>
  );
}
