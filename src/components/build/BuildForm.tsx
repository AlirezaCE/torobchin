"use client";

import { useId, useState, useTransition } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Button from "@/components/ui/Button";
import Chip from "@/components/ui/Chip";
import Slider, { type SliderScale } from "@/components/ui/Slider";
import GameChipPicker from "./GameChipPicker";
import { buildHref, isSubmittable, USAGES, type FormValues, type Usage } from "@/lib/build-query";
import {
  BUDGET_MAX_M,
  BUDGET_MIN_M,
  BUDGET_SLIDER_MAX_POS,
  budgetFromSliderPos,
  sliderPosFromBudget,
} from "@/lib/budget";
import { fa } from "@/lib/fa";
import { formatMillions, formatMillionsToman } from "@/lib/format";
import type { MetaApp, MetaGame, MetaTier } from "@/lib/view-types";

// 150–400M gets most of the track (see lib/budget.ts); the value is unchanged.
const BUDGET_SCALE: SliderScale = {
  maxPos: BUDGET_SLIDER_MAX_POS,
  toPos: sliderPosFromBudget,
  fromPos: budgetFromSliderPos,
};

// Two-step home form: step 1 «سیستم را برای چه می‌خواهی؟» (gaming / work /
// daily), step 2 the games OR the work types. RAM, monitor quality and the
// frame goal are chosen on the results page (BuildFilters).
export default function BuildForm({
  games,
  tiers,
  apps,
  values,
  setValues,
}: {
  games: MetaGame[] | null; // null = the server could not load the game list
  tiers: MetaTier[] | null; // demand tiers («بازی دیگه») selectable like games
  apps: MetaApp[] | null; // graphics-software profiles («کار»)
  values: FormValues;
  setValues: (v: FormValues) => void;
}) {
  const router = useRouter();
  // isPending stays true until the /build page has started rendering
  const [isPending, startTransition] = useTransition();
  const [showHint, setShowHint] = useState(false);
  const gamesQuestionId = useId();
  const budgetText = formatMillionsToman(values.budgetM * 1_000_000);

  const setUsage = (usage: Usage): void => {
    setShowHint(false);
    setValues({ ...values, usage });
  };

  const toggleGame = (id: string): void => {
    setShowHint(false);
    if (values.games.includes(id)) {
      setValues({ ...values, games: values.games.filter((g) => g !== id) });
    } else if (values.games.length < 3) {
      setValues({ ...values, games: [...values.games, id] });
    }
  };

  const toggleApp = (id: string): void => {
    setShowHint(false);
    if (values.apps.includes(id)) {
      setValues({ ...values, apps: values.apps.filter((a) => a !== id) });
    } else if (values.apps.length < 3) {
      setValues({ ...values, apps: [...values.apps, id] });
    }
  };

  const submittable = isSubmittable(values);

  // the first step that is still incomplete (usage, then games / software)
  const focusIncompleteStep = (): void => {
    const step = values.usage === null ? "usage" : values.usage === "gaming" ? "games" : "apps";
    document.querySelector<HTMLElement>(`[data-step="${step}"] button:not(:disabled), [data-step="${step}"] input`)?.focus();
  };

  const submit = (): void => {
    if (!submittable) {
      setShowHint(true);
      focusIncompleteStep();
      return;
    }
    startTransition(() => {
      router.push(buildHref(values));
    });
  };

  const hint =
    values.usage === null ? fa.home.needUsage : values.usage === "gaming" ? fa.home.needGame : fa.home.needApp;
  const maxGames = values.games.length >= 3;
  const maxApps = values.apps.length >= 3;

  return (
    <div className="flex flex-col gap-5">
      <Slider
        id="budget-slider"
        label={fa.home.budget}
        value={values.budgetM}
        displayValue={budgetText}
        valueText={budgetText}
        min={BUDGET_MIN_M}
        max={BUDGET_MAX_M}
        scale={BUDGET_SCALE}
        minLabel={formatMillions(BUDGET_MIN_M * 1_000_000)}
        maxLabel={fa.home.budgetMaxLabel}
        onValueChange={(budgetM) => setValues({ ...values, budgetM })}
      />

      <div>
        <p className="text-sm font-bold text-ink mb-2">{fa.home.usageQuestion}</p>
        <div data-step="usage" className="flex flex-wrap gap-2" role="group" aria-label={fa.home.usageQuestion}>
          {USAGES.map((u) => (
            <Chip key={u} selected={values.usage === u} onClick={() => setUsage(u)}>
              {fa.home.usage[u]}
            </Chip>
          ))}
        </div>
      </div>

      {values.usage === "gaming" && (
        <div className="flex flex-col gap-4">
          <div data-step="games">
            <p id={gamesQuestionId} className="text-sm font-bold text-ink mb-2">{fa.home.gamesQuestion}</p>
            {games === null ? (
              <p className="text-sm text-danger-ink">{fa.common.error}</p>
            ) : (
              <GameChipPicker
                games={games}
                selected={values.games}
                onToggle={toggleGame}
                labelledBy={gamesQuestionId}
              />
            )}
          </div>
          {tiers !== null && tiers.length > 0 && (
            <div>
              <p className="text-sm text-muted mb-2">{fa.home.otherGames}</p>
              <div className="flex flex-wrap gap-2">
                {tiers.map((t) => (
                  <Chip
                    key={t.id}
                    selected={values.games.includes(t.id)}
                    disabled={maxGames && !values.games.includes(t.id)}
                    onClick={() => toggleGame(t.id)}
                  >
                    {t.nameFa}
                  </Chip>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {values.usage === "work" && (
        <div data-step="apps">
          <p className="text-sm font-bold text-ink mb-2">{fa.home.appsQuestion}</p>
          {apps === null ? (
            <p className="text-sm text-danger-ink">{fa.common.error}</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {apps.map((a) => (
                <Chip
                  key={a.id}
                  selected={values.apps.includes(a.id)}
                  disabled={maxApps && !values.apps.includes(a.id)}
                  onClick={() => toggleApp(a.id)}
                >
                  {a.nameFa}
                </Chip>
              ))}
            </div>
          )}
        </div>
      )}

      {values.usage === "daily" && <p className="text-sm text-ink leading-6">{fa.home.dailyNote}</p>}

      <p className="text-[13px] text-muted leading-5">{fa.home.filtersLater}</p>

      <div className="flex flex-col gap-2">
        {/* until a purpose and a game / software are chosen the button looks
            inactive but stays clickable: the click says what is missing */}
        <Button variant="primary" fullWidth onClick={submit} disabled={isPending} inactive={!submittable && !isPending}>
          {isPending ? fa.common.loading : fa.home.submit}
        </Button>
        {showHint && !submittable && (
          <p className="text-sm text-danger-ink" role="alert">{hint}</p>
        )}
      </div>

      <p className="text-sm text-muted">
        {fa.home.upgradeHint}{" "}
        <Link href="/upgrade" className="text-brand hover:underline">{fa.home.upgradeLink}</Link>
      </p>
    </div>
  );
}
