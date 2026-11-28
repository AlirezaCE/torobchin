"use client";

import { useRouter } from "next/navigation";
import Chip from "@/components/ui/Chip";
import { buildHref, type FormValues, type Usage } from "@/lib/build-query";
import { fa } from "@/lib/fa";
import type { Res } from "@/lib/view-types";

export default function PresetChips({
  onSelect,
}: {
  onSelect?: (values: FormValues) => void;
}) {
  const router = useRouter();

  const go = (values: FormValues): void => {
    onSelect?.(values);
    router.push(buildHref(values));
  };

  // Phones: one horizontally scrollable row (bleeds to the screen edges).
  // md+: wrapped and centred.
  return (
    <div
      role="group"
      aria-label={fa.home.presetsLabel}
      className="flex gap-2 overflow-x-auto scrollbar-none -mx-4 px-4 pb-1 md:mx-0 md:px-0 md:pb-0 md:flex-wrap md:justify-center md:overflow-visible"
    >
      {fa.home.presets.map((preset) => (
        <Chip
          key={preset.label}
          onClick={() =>
            go({
              budgetM: preset.budget,
              usage: preset.usage as Usage,
              games: preset.games,
              apps: preset.apps ?? [],
              res: preset.res as Res,
              target: 0,
              ram: 16,
            })
          }
        >
          {preset.label}
        </Chip>
      ))}
    </div>
  );
}
