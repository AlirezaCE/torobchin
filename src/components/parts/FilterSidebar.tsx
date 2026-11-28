"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useRouter, useSearchParams, type ReadonlyURLSearchParams } from "next/navigation";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import Chip from "@/components/ui/Chip";
import Select from "@/components/ui/Select";
import { fa } from "@/lib/fa";
import { normalizeDigits } from "@/lib/format";
import type { FilterOptions } from "@/lib/view-types";

type Groups =
  | "chip"
  | "vram"
  | "socket"
  | "memoryType"
  | "formFactor"
  | "capacity"
  | "watt";

function groupsFor(category: string): Groups[] {
  switch (category) {
    case "gpu":
      return ["chip", "vram"];
    case "cpu":
      return ["socket"];
    case "motherboard":
      return ["socket", "memoryType", "formFactor"];
    case "ram":
      return ["memoryType", "capacity"];
    case "psu":
      return ["watt"];
    case "ssd":
      return ["capacity"];
    default:
      return []; // case/cooler → brand only
  }
}

const inputClass = "h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink";
const legendClass = "text-sm font-bold text-ink mb-2";
const SEARCH_DEBOUNCE_MS = 500;

type Filters = {
  q: string;
  min: string;
  max: string;
  brands: string[];
  chips: string[];
  vram: number[];
  socket: string;
  memoryType: string;
  formFactor: string;
  capacity: number[];
  watt: string;
};

const list = (v: string | null): string[] => (v ?? "").split(",").filter(Boolean);
const numList = (v: string | null): number[] => list(v).map(Number).filter(Number.isFinite);

function readFilters(sp: ReadonlyURLSearchParams): Filters {
  return {
    q: sp.get("q") ?? "",
    min: sp.get("min") ?? "",
    max: sp.get("max") ?? "",
    brands: list(sp.get("brand")),
    chips: list(sp.get("chip")),
    vram: numList(sp.get("vram")),
    socket: sp.get("socket") ?? "",
    memoryType: sp.get("memoryType") ?? "",
    formFactor: sp.get("formFactor") ?? "",
    capacity: numList(sp.get("capacity")),
    watt: sp.get("watt") ?? "",
  };
}

const EMPTY: Filters = {
  q: "", min: "", max: "", brands: [], chips: [], vram: [], socket: "", memoryType: "", formFactor: "", capacity: [], watt: "",
};

function FilterGroup({ legend, children }: { legend: string; children: ReactNode }) {
  return (
    <fieldset>
      <legend className={legendClass}>{legend}</legend>
      {children}
    </fieldset>
  );
}

export default function FilterSidebar({
  category,
  options,
}: {
  category: string;
  options: FilterOptions;
}) {
  const router = useRouter();
  const sp = useSearchParams();
  const ids = useId();
  const panelId = `${ids}-panel`;
  const searchId = `${ids}-q`;
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Filters>(() => readFilters(sp));
  const pushedQ = useRef<string | null>(null);
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Re-sync with the URL when it changes from outside (back/forward, a
  // category link, the sort select, «حذف»). Adjusting state during render is
  // React's recommended pattern for this (no extra effect pass).
  const spKey = sp.toString();
  const [syncedKey, setSyncedKey] = useState(spKey);
  if (spKey !== syncedKey) {
    setSyncedKey(spKey);
    const next = readFilters(sp);
    // keep what the user is still typing if this URL change is our own search push
    setF((cur) => ({ ...next, q: pushedQ.current !== null && next.q === pushedQ.current ? cur.q : next.q }));
  }

  useEffect(
    () => () => {
      if (searchTimer.current) clearTimeout(searchTimer.current);
    },
    [],
  );

  const set = <K extends keyof Filters>(key: K, value: Filters[K]): void => setF((cur) => ({ ...cur, [key]: value }));
  const toggle = <T,>(items: T[], v: T): T[] => (items.includes(v) ? items.filter((x) => x !== v) : [...items, v]);

  const go = (q: URLSearchParams, replace = false): void => {
    const qs = q.toString();
    const href = `/parts/${category}${qs ? `?${qs}` : ""}`;
    if (replace) router.replace(href, { scroll: false });
    else router.push(href);
  };

  const apply = (): void => {
    if (searchTimer.current) clearTimeout(searchTimer.current);
    const q = new URLSearchParams();
    const minN = Number(normalizeDigits(f.min).replace(/[^\d]/g, ""));
    const maxN = Number(normalizeDigits(f.max).replace(/[^\d]/g, ""));
    const text = f.q.trim();
    if (text) q.set("q", text);
    if (f.min && Number.isFinite(minN) && minN > 0) q.set("min", String(minN));
    if (f.max && Number.isFinite(maxN) && maxN > 0) q.set("max", String(maxN));
    if (f.brands.length) q.set("brand", f.brands.join(","));
    if (f.chips.length) q.set("chip", f.chips.join(","));
    if (f.vram.length) q.set("vram", f.vram.join(","));
    if (f.socket) q.set("socket", f.socket);
    if (f.memoryType) q.set("memoryType", f.memoryType);
    if (f.formFactor) q.set("formFactor", f.formFactor);
    if (f.capacity.length) q.set("capacity", f.capacity.join(","));
    if (f.watt) q.set("watt", f.watt);
    const sort = sp.get("sort");
    if (sort) q.set("sort", sort);
    pushedQ.current = text;
    go(q);
  };

  // typing in the search box updates ?q= on its own after a short pause;
  // the other filters still wait for «اعمال فیلتر»
  const onSearchChange = (value: string): void => {
    set("q", value);
    if (searchTimer.current) clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => {
      const text = value.trim();
      if (text === (sp.get("q") ?? "")) return;
      const q = new URLSearchParams(sp.toString());
      if (text) q.set("q", text);
      else q.delete("q");
      q.delete("page");
      pushedQ.current = text;
      go(q, true);
    }, SEARCH_DEBOUNCE_MS);
  };

  const onSubmit = (e: FormEvent<HTMLFormElement>): void => {
    e.preventDefault();
    apply();
  };

  const clear = (): void => {
    if (searchTimer.current) clearTimeout(searchTimer.current);
    setF(EMPTY);
    pushedQ.current = null;
    router.push(`/parts/${category}`);
  };

  const groups = groupsFor(category);
  // «generic» alone is not a real choice (unbranded parts only)
  const showBrands = options.brands.length > 0 && !options.brands.every((b) => b.trim().toLowerCase() === "generic");

  return (
    <div className="md:w-[240px] md:shrink-0 w-full">
      <div className="md:hidden mb-3">
        <button
          type="button"
          className="inline-flex items-center justify-center h-8 pointer-coarse:h-11 px-4 rounded text-sm text-ink bg-surface border border-line hover:bg-hover"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls={panelId}
        >
          {fa.parts.filters}
        </button>
      </div>
      <Card className={open ? "" : "hidden md:block"}>
        <form id={panelId} onSubmit={onSubmit} className="flex flex-col gap-4" role="search" aria-label={fa.parts.filters}>
          <div>
            <label htmlFor={searchId} className={`block ${legendClass}`}>{fa.parts.search}</label>
            <input
              id={searchId}
              type="search"
              name="q"
              className={inputClass}
              placeholder={fa.parts.searchPlaceholder}
              value={f.q}
              onChange={(e) => onSearchChange(e.target.value)}
              maxLength={80}
              dir="auto"
              enterKeyHint="search"
            />
          </div>

          <FilterGroup legend={fa.parts.price}>
            <div className="flex items-center gap-2">
              <input
                className={inputClass}
                inputMode="numeric"
                placeholder={fa.parts.priceFrom}
                value={f.min}
                onChange={(e) => set("min", e.target.value)}
                aria-label={`${fa.parts.price} ${fa.parts.priceFrom}`}
              />
              <span className="text-xs text-muted">{fa.parts.toman}</span>
              <input
                className={inputClass}
                inputMode="numeric"
                placeholder={fa.parts.priceTo}
                value={f.max}
                onChange={(e) => set("max", e.target.value)}
                aria-label={`${fa.parts.price} ${fa.parts.priceTo}`}
              />
              <span className="text-xs text-muted">{fa.parts.toman}</span>
            </div>
          </FilterGroup>

          {showBrands && (
            <FilterGroup legend={fa.parts.brand}>
              <div className="flex flex-wrap gap-2">
                {options.brands.map((b) => (
                  <Chip key={b} selected={f.brands.includes(b)} onClick={() => set("brands", toggle(f.brands, b))}>
                    {b}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("chip") && options.chips.length > 0 && (
            <FilterGroup legend={fa.parts.groups.chip}>
              <div className="flex flex-col gap-2 max-h-56 overflow-y-auto">
                {options.chips.map((c) => (
                  <label key={c.id} className="flex items-center gap-2 cursor-pointer pointer-coarse:min-h-11" dir="auto">
                    <input
                      type="checkbox"
                      checked={f.chips.includes(c.id)}
                      onChange={() => set("chips", toggle(f.chips, c.id))}
                    />
                    <span className="text-sm text-ink">{c.name}</span>
                  </label>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("vram") && options.vram.length > 0 && (
            <FilterGroup legend={fa.parts.groups.vram}>
              <div className="flex flex-wrap gap-2">
                {options.vram.map((v) => (
                  <Chip key={v} selected={f.vram.includes(v)} onClick={() => set("vram", toggle(f.vram, v))}>
                    {String(v)}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("socket") && options.sockets.length > 0 && (
            <FilterGroup legend={fa.parts.groups.socket}>
              <div className="flex flex-wrap gap-2">
                {options.sockets.map((s) => (
                  <Chip key={s} selected={f.socket === s} onClick={() => set("socket", f.socket === s ? "" : s)}>
                    {s}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("memoryType") && options.memoryTypes.length > 0 && (
            <FilterGroup legend={fa.parts.groups.memoryType}>
              <div className="flex flex-wrap gap-2">
                {options.memoryTypes.map((m) => (
                  <Chip key={m} selected={f.memoryType === m} onClick={() => set("memoryType", f.memoryType === m ? "" : m)}>
                    {m}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("formFactor") && options.formFactors.length > 0 && (
            <FilterGroup legend={fa.parts.groups.formFactor}>
              <div className="flex flex-wrap gap-2">
                {options.formFactors.map((ff) => (
                  <Chip key={ff} selected={f.formFactor === ff} onClick={() => set("formFactor", f.formFactor === ff ? "" : ff)}>
                    {ff}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("capacity") && options.capacities.length > 0 && (
            <FilterGroup legend={fa.parts.groups.capacity}>
              <div className="flex flex-wrap gap-2">
                {options.capacities.map((c) => (
                  <Chip key={c} selected={f.capacity.includes(c)} onClick={() => set("capacity", toggle(f.capacity, c))}>
                    {String(c)}
                  </Chip>
                ))}
              </div>
            </FilterGroup>
          )}

          {groups.includes("watt") && options.watts.length > 0 && (
            <FilterGroup legend={fa.parts.groups.watt}>
              <Select value={f.watt} onChange={(e) => set("watt", e.target.value)} ariaLabel={fa.parts.groups.watt}>
                <option value="">{fa.parts.all}</option>
                {options.watts.map((w) => (
                  <option key={w} value={String(w)}>{`${w} ${fa.common.watt}+`}</option>
                ))}
              </Select>
            </FilterGroup>
          )}

          <div className="flex gap-2">
            <Button variant="primary" type="submit">{fa.parts.apply}</Button>
            <Button variant="neutral" onClick={clear}>{fa.parts.clear}</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}

// Only the sort select. (The old «فقط موجودها» chip was removed: the list only
// ever contains products with an in-stock offer, so that chip did nothing.)
export function ResultsControls({
  category,
  sort,
}: {
  category: string;
  sort: string;
}) {
  const router = useRouter();
  const sp = useSearchParams();

  const push = (key: string, value: string): void => {
    const q = new URLSearchParams(sp.toString());
    if (value) q.set(key, value);
    else q.delete(key);
    q.delete("page");
    router.push(`/parts/${category}${q.toString() ? `?${q.toString()}` : ""}`);
  };

  const sortOptions = Object.entries(fa.parts.sorts).filter(
    ([k]) => k !== "value" || category === "gpu" || category === "cpu",
  );

  return (
    <div className="flex items-center justify-end gap-3 mb-3">
      <div className="w-40">
        <Select
          value={sort || "price_asc"}
          onChange={(e) => push("sort", e.target.value === "price_asc" ? "" : e.target.value)}
          ariaLabel={fa.parts.sort}
        >
          {sortOptions.map(([k, label]) => (
            <option key={k} value={k}>{label}</option>
          ))}
        </Select>
      </div>
    </div>
  );
}
