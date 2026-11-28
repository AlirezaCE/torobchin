"use client";

import {
  createContext,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  useTransition,
  type FormEvent,
  type ReactNode,
  type TransitionStartFunction,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import Chip from "@/components/ui/Chip";
import Select from "@/components/ui/Select";
import Spinner from "@/components/ui/Spinner";
import { faCommon } from "@/lib/fa/common";
import { faParts } from "@/lib/fa/parts";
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
/** pause after the last keystroke (search box and price fields) before the list reloads */
const DEBOUNCE_MS = 500;

// One transition for the whole listing: the filters, the sort select and the
// result grid all watch it, so the grid can dim while a new list loads.
const TransitionCtx = createContext<TransitionStartFunction | null>(null);
function useListTransition(): TransitionStartFunction {
  const t = useContext(TransitionCtx);
  if (!t) throw new Error("FilterSidebar must be rendered inside PartsListing");
  return t;
}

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

type Getter = { get: (key: string) => string | null };

const list = (v: string | null): string[] => (v ?? "").split(",").filter(Boolean);
const numList = (v: string | null): number[] => list(v).map(Number).filter(Number.isFinite);

function readFilters(sp: Getter): Filters {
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

/** Filters as a query string for /parts/<category> (the sort is kept). */
function filtersToQuery(f: Filters, sort: string | null): URLSearchParams {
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
  if (sort) q.set("sort", sort);
  return q;
}

function FilterGroup({ legend, children }: { legend: string; children: ReactNode }) {
  return (
    <fieldset>
      <legend className={legendClass}>{legend}</legend>
      {children}
    </fieldset>
  );
}

/** The whole list area: filter sidebar + sort + the server-rendered result
 *  (children). Filters apply by themselves; while the new list loads the
 *  result dims and a small spinner shows (one shared useTransition). */
export default function PartsListing({
  category,
  options,
  sort,
  children,
}: {
  category: string;
  options: FilterOptions;
  sort: string;
  children: ReactNode;
}) {
  const [pending, startTransition] = useTransition();
  return (
    <TransitionCtx.Provider value={startTransition}>
      <div className="flex flex-col md:flex-row gap-4 mt-4 items-start">
        <FilterSidebar category={category} options={options} />
        <div className="flex-1 min-w-0 w-full">
          <ResultsControls category={category} sort={sort} pending={pending} />
          <div aria-busy={pending} className={`transition-opacity ${pending ? "opacity-50 pointer-events-none" : ""}`}>
            {children}
          </div>
        </div>
      </div>
    </TransitionCtx.Provider>
  );
}

function FilterSidebar({ category, options }: { category: string; options: FilterOptions }) {
  const router = useRouter();
  const sp = useSearchParams();
  const startTransition = useListTransition();
  const ids = useId();
  const panelId = `${ids}-panel`;
  const searchId = `${ids}-q`;
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<Filters>(() => readFilters(sp));
  const fRef = useRef(f); // latest values for the debounced commit
  const spKey = sp.toString();
  const spKeyRef = useRef(spKey);
  const pushedKey = useRef<string | null>(null); // the query WE last pushed
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Re-sync with the URL when it changes from outside (back/forward, a
  // category link, the sort select) — but not for our own pushes, so what the
  // user is still typing is never overwritten.
  useEffect(() => {
    spKeyRef.current = spKey;
    if (pushedKey.current === spKey) return;
    const next = readFilters(new URLSearchParams(spKey));
    fRef.current = next;
    setF(next);
  }, [spKey]);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const commit = (cur: Filters, replace: boolean): void => {
    if (timer.current) clearTimeout(timer.current);
    const sort = new URLSearchParams(spKeyRef.current).get("sort");
    const qs = filtersToQuery(cur, sort).toString();
    if (qs === spKeyRef.current) return; // nothing changed
    pushedKey.current = qs;
    const href = `/parts/${category}${qs ? `?${qs}` : ""}`;
    startTransition(() => {
      if (replace) router.replace(href, { scroll: false });
      else router.push(href, { scroll: false });
    });
  };

  /** chips / checkboxes / selects apply at once; typed text waits for a pause */
  const update = (patch: Partial<Filters>, mode: "now" | "debounced" = "now"): void => {
    const next = { ...fRef.current, ...patch };
    fRef.current = next;
    setF(next);
    if (mode === "now") {
      commit(next, false);
    } else {
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => commit(fRef.current, true), DEBOUNCE_MS);
    }
  };
  const toggle = <T,>(items: T[], v: T): T[] => (items.includes(v) ? items.filter((x) => x !== v) : [...items, v]);

  // Enter in a field applies right away
  const onSubmit = (e: FormEvent<HTMLFormElement>): void => {
    e.preventDefault();
    commit(fRef.current, true);
  };

  const clear = (): void => {
    if (timer.current) clearTimeout(timer.current);
    fRef.current = EMPTY;
    setF(EMPTY);
    pushedKey.current = "";
    startTransition(() => router.push(`/parts/${category}`, { scroll: false }));
  };

  const groups = groupsFor(category);
  // «generic» alone is not a real choice (unbranded parts only)
  const showBrands = options.brands.length > 0 && !options.brands.every((b) => b.trim().toLowerCase() === "generic");

  return (
    <div className="md:w-[240px] md:shrink-0 w-full">
      <Card>
        <form onSubmit={onSubmit} role="search" aria-label={faParts.filters} className="flex flex-col">
          {/* the search box stays visible on phones; only the rest collapses */}
          <div>
            <label htmlFor={searchId} className={`block ${legendClass}`}>{faParts.search}</label>
            <input
              id={searchId}
              type="search"
              name="q"
              className={inputClass}
              placeholder={faParts.searchPlaceholder}
              value={f.q}
              onChange={(e) => update({ q: e.target.value }, "debounced")}
              maxLength={80}
              dir="auto"
              enterKeyHint="search"
            />
          </div>

          <div className="md:hidden mt-3">
            <button
              type="button"
              className="inline-flex items-center justify-center w-full h-8 pointer-coarse:h-11 px-4 rounded text-sm text-ink bg-surface border border-line hover:bg-hover"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              aria-controls={panelId}
            >
              {faParts.filters}
            </button>
          </div>

          <div id={panelId} className={`${open ? "flex" : "hidden"} md:flex flex-col gap-4 mt-4`}>
            <FilterGroup legend={faParts.price}>
              <div className="flex items-center gap-2">
                <input
                  className={inputClass}
                  inputMode="numeric"
                  placeholder={faParts.priceFrom}
                  value={f.min}
                  onChange={(e) => update({ min: e.target.value }, "debounced")}
                  aria-label={`${faParts.price} ${faParts.priceFrom}`}
                />
                <span className="text-[13px] text-muted">{faParts.toman}</span>
                <input
                  className={inputClass}
                  inputMode="numeric"
                  placeholder={faParts.priceTo}
                  value={f.max}
                  onChange={(e) => update({ max: e.target.value }, "debounced")}
                  aria-label={`${faParts.price} ${faParts.priceTo}`}
                />
                <span className="text-[13px] text-muted">{faParts.toman}</span>
              </div>
            </FilterGroup>

            {showBrands && (
              <FilterGroup legend={faParts.brand}>
                <div className="flex flex-wrap gap-2">
                  {options.brands.map((b) => (
                    <Chip key={b} selected={f.brands.includes(b)} onClick={() => update({ brands: toggle(f.brands, b) })}>
                      {b}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("chip") && options.chips.length > 0 && (
              <FilterGroup legend={faParts.groups.chip}>
                <div className="flex flex-col gap-2 max-h-56 overflow-y-auto">
                  {options.chips.map((c) => (
                    <label key={c.id} className="flex items-center gap-2 cursor-pointer pointer-coarse:min-h-11" dir="auto">
                      <input
                        type="checkbox"
                        checked={f.chips.includes(c.id)}
                        onChange={() => update({ chips: toggle(f.chips, c.id) })}
                      />
                      <span className="text-sm text-ink">{c.name}</span>
                    </label>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("vram") && options.vram.length > 0 && (
              <FilterGroup legend={faParts.groups.vram}>
                <div className="flex flex-wrap gap-2">
                  {options.vram.map((v) => (
                    <Chip key={v} selected={f.vram.includes(v)} onClick={() => update({ vram: toggle(f.vram, v) })}>
                      {String(v)}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("socket") && options.sockets.length > 0 && (
              <FilterGroup legend={faParts.groups.socket}>
                <div className="flex flex-wrap gap-2">
                  {options.sockets.map((s) => (
                    <Chip key={s} selected={f.socket === s} onClick={() => update({ socket: f.socket === s ? "" : s })}>
                      {s}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("memoryType") && options.memoryTypes.length > 0 && (
              <FilterGroup legend={faParts.groups.memoryType}>
                <div className="flex flex-wrap gap-2">
                  {options.memoryTypes.map((m) => (
                    <Chip key={m} selected={f.memoryType === m} onClick={() => update({ memoryType: f.memoryType === m ? "" : m })}>
                      {m}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("formFactor") && options.formFactors.length > 0 && (
              <FilterGroup legend={faParts.groups.formFactor}>
                <div className="flex flex-wrap gap-2">
                  {options.formFactors.map((ff) => (
                    <Chip key={ff} selected={f.formFactor === ff} onClick={() => update({ formFactor: f.formFactor === ff ? "" : ff })}>
                      {ff}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("capacity") && options.capacities.length > 0 && (
              <FilterGroup legend={faParts.groups.capacity}>
                <div className="flex flex-wrap gap-2">
                  {options.capacities.map((c) => (
                    <Chip key={c} selected={f.capacity.includes(c)} onClick={() => update({ capacity: toggle(f.capacity, c) })}>
                      {String(c)}
                    </Chip>
                  ))}
                </div>
              </FilterGroup>
            )}

            {groups.includes("watt") && options.watts.length > 0 && (
              <FilterGroup legend={faParts.groups.watt}>
                <Select value={f.watt} onChange={(e) => update({ watt: e.target.value })} ariaLabel={faParts.groups.watt}>
                  <option value="">{faParts.all}</option>
                  {options.watts.map((w) => (
                    <option key={w} value={String(w)}>{`${w} ${faCommon.watt}+`}</option>
                  ))}
                </Select>
              </FilterGroup>
            )}

            <div>
              <Button variant="neutral" onClick={clear}>{faParts.clear}</Button>
            </div>
          </div>
        </form>
      </Card>
    </div>
  );
}

// Only the sort select (+ the pending note). (The old «فقط موجودها» chip was
// removed: the list only ever contains products with an in-stock offer.)
function ResultsControls({
  category,
  sort,
  pending,
}: {
  category: string;
  sort: string;
  pending: boolean;
}) {
  const router = useRouter();
  const sp = useSearchParams();
  const startTransition = useListTransition();

  const push = (key: string, value: string): void => {
    const q = new URLSearchParams(sp.toString());
    if (value) q.set(key, value);
    else q.delete(key);
    q.delete("page");
    startTransition(() =>
      router.push(`/parts/${category}${q.toString() ? `?${q.toString()}` : ""}`, { scroll: false }),
    );
  };

  const sortOptions = Object.entries(faParts.sorts).filter(
    ([k]) => k !== "value" || category === "gpu" || category === "cpu",
  );

  return (
    <div className="flex items-center justify-between gap-3 mb-3 min-h-10">
      {/* always in the DOM so screen readers announce the text when it appears */}
      <p role="status" className="flex items-center gap-2 text-[13px] text-muted">
        {pending && (
          <>
            <Spinner bare size={14} />
            {faParts.filtersPending}
          </>
        )}
      </p>
      <div className="w-40">
        <Select
          value={sort || "price_asc"}
          onChange={(e) => push("sort", e.target.value === "price_asc" ? "" : e.target.value)}
          ariaLabel={faParts.sort}
        >
          {sortOptions.map(([k, label]) => (
            <option key={k} value={k}>{label}</option>
          ))}
        </Select>
      </div>
    </div>
  );
}
