"use client";

import { useCallback, useId, useState, useTransition, type Dispatch, type SetStateAction } from "react";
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
import { rememberLastSearch } from "@/lib/use-last-search";
import { faCommon } from "@/lib/fa/common";
import { faHome } from "@/lib/fa/home";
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
  /** the page's useState setter: functional updates keep the toggles below stable */
  setValues: Dispatch<SetStateAction<FormValues>>;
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

  // stable identities (functional updates): the memoized GameChipPicker is not
  // re-rendered by every budget-slider tick
  const toggleGame = useCallback(
    (id: string): void => {
      setShowHint(false);
      setValues((v) =>
        v.games.includes(id)
          ? { ...v, games: v.games.filter((g) => g !== id) }
          : v.games.length < 3
            ? { ...v, games: [...v.games, id] }
            : v,
      );
    },
    [setValues],
  );

  const toggleApp = useCallback(
    (id: string): void => {
      setShowHint(false);
      setValues((v) =>
        v.apps.includes(id)
          ? { ...v, apps: v.apps.filter((a) => a !== id) }
          : v.apps.length < 3
            ? { ...v, apps: [...v.apps, id] }
            : v,
      );
    },
    [setValues],
  );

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
    rememberLastSearch(values); // «آخرین جستجو» chip on the next visit
    startTransition(() => {
      router.push(buildHref(values));
    });
  };

  const hint =
    values.usage === null ? faHome.needUsage : values.usage === "gaming" ? faHome.needGame : faHome.needApp;
  const maxGames = values.games.length >= 3;
  const maxApps = values.apps.length >= 3;

  return (
    <div className="flex flex-col gap-5">
      <Slider
        id="budget-slider"
        label={faHome.budget}
        value={values.budgetM}
        displayValue={budgetText}
        valueText={budgetText}
        min={BUDGET_MIN_M}
        max={BUDGET_MAX_M}
        scale={BUDGET_SCALE}
        minLabel={formatMillions(BUDGET_MIN_M * 1_000_000)}
        maxLabel={faHome.budgetMaxLabel}
        onValueChange={(budgetM) => setValues((v) => ({ ...v, budgetM }))}
      />

      <div>
        <p className="text-sm font-bold text-ink mb-2">{faHome.usageQuestion}</p>
        <div data-step="usage" className="flex flex-wrap gap-2" role="group" aria-label={faHome.usageQuestion}>
          {USAGES.map((u) => (
            <Chip key={u} selected={values.usage === u} onClick={() => setUsage(u)}>
              {faHome.usage[u]}
            </Chip>
          ))}
        </div>
      </div>

      {values.usage === "gaming" && (
        <div className="flex flex-col gap-4">
          <div data-step="games">
            <p id={gamesQuestionId} className="text-sm font-bold text-ink mb-2">{faHome.gamesQuestion}</p>
            {games === null ? (
              <p className="text-sm text-danger-ink">{faCommon.error}</p>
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
              <p className="text-sm text-muted mb-2">{faHome.otherGames}</p>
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
          <p className="text-sm font-bold text-ink mb-2">{faHome.appsQuestion}</p>
          {apps === null ? (
            <p className="text-sm text-danger-ink">{faCommon.error}</p>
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

      {values.usage === "daily" && <p className="text-sm text-ink leading-6">{faHome.dailyNote}</p>}

      <p className="text-[13px] text-muted leading-5">{faHome.filtersLater}</p>

      <div className="flex flex-col gap-2">
        {/* until a purpose and a game / software are chosen the button looks
            inactive but stays clickable: the click says what is missing */}
        <Button variant="primary" fullWidth onClick={submit} disabled={isPending} inactive={!submittable && !isPending}>
          {isPending ? faCommon.loading : faHome.submit}
        </Button>
        {showHint && !submittable && (
          <p className="text-sm text-danger-ink" role="alert">{hint}</p>
        )}
      </div>

      <p className="text-sm text-muted">
        {faHome.upgradeHint}{" "}
        <Link href="/upgrade" className="text-brand hover:underline">{faHome.upgradeLink}</Link>
      </p>
    </div>
  );
}
