"use client";

import { memo, useId } from "react";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import Chip from "@/components/ui/Chip";
import GameChipPicker from "@/components/build/GameChipPicker";
import SectionTitle from "@/components/ui/SectionTitle";
import Slider from "@/components/ui/Slider";
import Spinner from "@/components/ui/Spinner";
import { UPGRADE_BUDGET_MAX_M, UPGRADE_BUDGET_MIN_M } from "@/lib/budget";
import { faCommon } from "@/lib/fa/common";
import { faHome } from "@/lib/fa/home";
import { faUpgrade } from "@/lib/fa/upgrade";
import { formatMillionsToman } from "@/lib/format";
import type { MetaResponse } from "@/lib/view-types";
import type { UpgradeFormState } from "./upgrade-query";

const MAX_PICKS = 3;

type ChipsProps = {
  meta: MetaResponse | null;
  games: string[];
  apps: string[];
  res: UpgradeFormState["res"];
  update: (patch: Partial<UpgradeFormState>) => void;
};

/** Games / apps / resolution pickers. Memoized: the budget slider fires on every
 *  tick and must not re-render the chip lists (props here are stable between ticks). */
const WantsChips = memo(function WantsChips({ meta, games, apps, res, update }: ChipsProps) {
  const gamesLegendId = `${useId()}-games`;

  const toggleGame = (id: string): void => {
    if (games.includes(id)) {
      if (apps.length === 0 && games.length === 1) return; // min 1 workload
      update({ games: games.filter((g) => g !== id) });
    } else if (games.length < MAX_PICKS) {
      update({ games: [...games, id] });
    }
  };

  const toggleApp = (id: string): void => {
    if (apps.includes(id)) {
      if (games.length === 0 && apps.length === 1) return; // min 1 workload
      update({ apps: apps.filter((a) => a !== id) });
    } else if (apps.length < MAX_PICKS) {
      update({ apps: [...apps, id] });
    }
  };

  const maxApps = apps.length >= MAX_PICKS;

  return (
    <>
        <fieldset>
          <legend id={gamesLegendId} className="text-sm font-bold text-ink mb-2">{faHome.games}</legend>
          <GameChipPicker
            games={meta?.games ?? []}
            selected={games}
            onToggle={toggleGame}
            max={MAX_PICKS}
            labelledBy={gamesLegendId}
          />
        </fieldset>
        <fieldset>
          <legend className="text-sm font-bold text-ink mb-2">{faHome.appsSection}</legend>
          <div className="flex flex-wrap gap-2">
            {(meta?.apps ?? []).map((a) => (
              <Chip
                key={a.id}
                selected={apps.includes(a.id)}
                disabled={maxApps && !apps.includes(a.id)}
                onClick={() => toggleApp(a.id)}
              >
                {a.nameFa}
              </Chip>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="text-sm font-bold text-ink mb-2">{faHome.resolution}</legend>
          <div className="flex flex-wrap gap-2">
            <Chip selected={res === "1080p"} onClick={() => update({ res: "1080p" })}>{faHome.res1080}</Chip>
            <Chip selected={res === "1440p"} onClick={() => update({ res: "1440p" })}>{faHome.res1440}</Chip>
          </div>
        </fieldset>
    </>
  );
});

/** «چه می‌خواهی؟»: budget, games, software, resolution and the submit button. */
export default function UpgradeWants({
  meta,
  form,
  update,
  loading,
  error,
  onSubmit,
}: {
  meta: MetaResponse | null;
  form: UpgradeFormState;
  update: (patch: Partial<UpgradeFormState>) => void;
  loading: boolean;
  error: string | null;
  onSubmit: () => void;
}) {
  const budgetId = `${useId()}-budget`;
  const metaError = meta === null; // the server page could not load /api/meta

  return (
    <Card large>
      <SectionTitle>{faUpgrade.wantTitle}</SectionTitle>
      {metaError && <p role="alert" className="text-sm text-danger-ink mb-3">{faCommon.error}</p>}
      <div className="flex flex-col gap-5">
        <Slider
          id={budgetId}
          label={faUpgrade.budget}
          value={form.budgetM}
          displayValue={formatMillionsToman(form.budgetM * 1_000_000)}
          min={UPGRADE_BUDGET_MIN_M}
          max={UPGRADE_BUDGET_MAX_M}
          step={1}
          minLabel={faUpgrade.budgetMin}
          maxLabel={faUpgrade.budgetMax}
          onChange={(e) => update({ budgetM: Number(e.target.value) })}
        />
        <WantsChips meta={meta} games={form.games} apps={form.apps} res={form.res} update={update} />
        <div className="flex items-center gap-3">
          <Button variant="primary" fullWidth onClick={onSubmit} disabled={loading}>
            {faUpgrade.submit}
          </Button>
          {loading && <Spinner bare />}
        </div>
        {error && <p role="alert" className="text-sm text-danger-ink">{error}</p>}
      </div>
    </Card>
  );
}
