"use client";

import { useId } from "react";
import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";
import Chip from "@/components/ui/Chip";
import GameChipPicker from "@/components/build/GameChipPicker";
import SectionTitle from "@/components/ui/SectionTitle";
import Slider from "@/components/ui/Slider";
import Spinner from "@/components/ui/Spinner";
import { UPGRADE_BUDGET_MAX_M, UPGRADE_BUDGET_MIN_M } from "@/lib/budget";
import { fa } from "@/lib/fa";
import { formatMillionsToman } from "@/lib/format";
import type { MetaResponse } from "@/lib/view-types";
import type { UpgradeFormState } from "./upgrade-query";

const MAX_PICKS = 3;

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
  const gamesLegendId = `${useId()}-games`;
  const metaError = meta === null; // the server page could not load /api/meta

  const toggleGame = (id: string): void => {
    if (form.games.includes(id)) {
      if (form.apps.length === 0 && form.games.length === 1) return; // min 1 workload
      update({ games: form.games.filter((g) => g !== id) });
    } else if (form.games.length < MAX_PICKS) {
      update({ games: [...form.games, id] });
    }
  };

  const toggleApp = (id: string): void => {
    if (form.apps.includes(id)) {
      if (form.games.length === 0 && form.apps.length === 1) return; // min 1 workload
      update({ apps: form.apps.filter((a) => a !== id) });
    } else if (form.apps.length < MAX_PICKS) {
      update({ apps: [...form.apps, id] });
    }
  };

  const maxApps = form.apps.length >= MAX_PICKS;

  return (
    <Card large>
      <SectionTitle>{fa.upgrade.wantTitle}</SectionTitle>
      {metaError && <p role="alert" className="text-sm text-danger-ink mb-3">{fa.common.error}</p>}
      <div className="flex flex-col gap-5">
        <Slider
          id={budgetId}
          label={fa.upgrade.budget}
          value={form.budgetM}
          displayValue={formatMillionsToman(form.budgetM * 1_000_000)}
          min={UPGRADE_BUDGET_MIN_M}
          max={UPGRADE_BUDGET_MAX_M}
          step={1}
          minLabel={fa.upgrade.budgetMin}
          maxLabel={fa.upgrade.budgetMax}
          onChange={(e) => update({ budgetM: Number(e.target.value) })}
        />
        <fieldset>
          <legend id={gamesLegendId} className="text-sm font-bold text-ink mb-2">{fa.home.games}</legend>
          <GameChipPicker
            games={meta?.games ?? []}
            selected={form.games}
            onToggle={toggleGame}
            max={MAX_PICKS}
            labelledBy={gamesLegendId}
          />
        </fieldset>
        <fieldset>
          <legend className="text-sm font-bold text-ink mb-2">{fa.home.appsSection}</legend>
          <div className="flex flex-wrap gap-2">
            {(meta?.apps ?? []).map((a) => (
              <Chip
                key={a.id}
                selected={form.apps.includes(a.id)}
                disabled={maxApps && !form.apps.includes(a.id)}
                onClick={() => toggleApp(a.id)}
              >
                {a.nameFa}
              </Chip>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="text-sm font-bold text-ink mb-2">{fa.home.resolution}</legend>
          <div className="flex flex-wrap gap-2">
            <Chip selected={form.res === "1080p"} onClick={() => update({ res: "1080p" })}>{fa.home.res1080}</Chip>
            <Chip selected={form.res === "1440p"} onClick={() => update({ res: "1440p" })}>{fa.home.res1440}</Chip>
          </div>
        </fieldset>
        <div className="flex items-center gap-3">
          <Button variant="primary" fullWidth onClick={onSubmit} disabled={loading}>
            {fa.upgrade.submit}
          </Button>
          {loading && <Spinner bare />}
        </div>
        {error && <p role="alert" className="text-sm text-danger-ink">{error}</p>}
      </div>
    </Card>
  );
}
