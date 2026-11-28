"use client";

import { memo, useId, useMemo, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import Chip from "@/components/ui/Chip";
import { faHome } from "@/lib/fa/home";
import { toFaDigits } from "@/lib/format";
import { matchesSearch, normalizeSearchText } from "@/lib/search-text";
import type { MetaGame } from "@/lib/view-types";

/** Shows the most popular games (+ the selected ones) and hides the rest
 *  behind «بیشتر (N)», with a small filter box once expanded. Same chip
 *  semantics as before: aria-pressed, at most `max` selected. */
function GameChipPicker({
  games,
  selected,
  onToggle,
  max = 3,
  initialCount = 8,
  labelledBy,
}: {
  games: MetaGame[];
  selected: string[];
  onToggle: (id: string) => void;
  max?: number;
  /** how many games are visible before «بیشتر» */
  initialCount?: number;
  /** id of the visible question that names this group */
  labelledBy?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const [query, setQuery] = useState("");
  const listId = useId();
  const full = selected.length >= max;

  // games with their own benchmarks (no demand `tier`: CS2, Warzone, …) first,
  // then the ones flagged popular in Iran (meta.popularIr), then list order
  const top = useMemo(() => {
    const ordered = [
      ...games.filter((g) => !g.tier),
      ...games.filter((g) => g.tier && g.popularIr),
      ...games,
    ];
    const ids = [...new Set(ordered.map((g) => g.id))].slice(0, initialCount);
    return new Set(ids);
  }, [games, initialCount]);

  const hiddenCount = games.filter((g) => !top.has(g.id)).length;
  // both sides are normalised: Arabic ي/ك, ZWNJ and Persian digits still match
  const q = normalizeSearchText(query);
  const visible = expanded
    ? games.filter((g) => !q || matchesSearch(g.nameFa, q) || g.id.includes(q.replace(/ /g, "-")))
    : games.filter((g) => top.has(g.id) || selected.includes(g.id));

  return (
    <div className="flex flex-col gap-2">
      {expanded && games.length > initialCount && (
        <label className="relative block max-w-xs">
          <span className="sr-only">{faHome.gameFilter}</span>
          <Search size={14} className="absolute top-1/2 -translate-y-1/2 start-3 text-muted" aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={faHome.gameFilter}
            className="w-full h-8 pointer-coarse:h-11 rounded-2xl border border-line bg-surface ps-8 pe-3 text-[13px] text-ink placeholder:text-muted"
          />
        </label>
      )}
      <div id={listId} className="flex flex-wrap gap-2" role="group" aria-labelledby={labelledBy}>
        {visible.map((g) => {
          const on = selected.includes(g.id);
          return (
            <Chip key={g.id} selected={on} disabled={full && !on} onClick={() => onToggle(g.id)}>
              {g.nameFa}
            </Chip>
          );
        })}
        {expanded && visible.length === 0 && <p className="text-[13px] text-muted py-1">{faHome.gameFilterEmpty}</p>}
        {hiddenCount > 0 && (
          <button
            type="button"
            className="inline-flex items-center gap-1 min-h-[30px] pointer-coarse:min-h-11 px-[10px] rounded-2xl border border-dashed border-muted text-[13px] font-bold text-ink hover:bg-hover"
            aria-expanded={expanded}
            aria-controls={listId}
            onClick={() => {
              setExpanded((v) => !v);
              setQuery("");
            }}
          >
            {expanded ? faHome.lessItems : faHome.moreItems(toFaDigits(hiddenCount))}
            <ChevronDown size={14} className={`transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  );
}

// memoized: parents re-render on every budget-slider tick, the chips need not
export default memo(GameChipPicker);
