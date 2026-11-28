// Frontend-side view types for the Django API responses (the backend used to
// live in src/lib/*; after the port these shapes describe JSON over HTTP).
// Keep in sync with backend/core/domain/*.py response dicts.
import type { Usage } from "@/lib/build-query";

export type Category =
  | "gpu"
  | "cpu"
  | "motherboard"
  | "ram"
  | "psu"
  | "case"
  | "ssd"
  | "cooler";

export type Res = "1080p" | "1440p";
export type Limiter = "gpu" | "cpu" | "balanced";

export const CATEGORY_VALUES: Category[] = [
  "gpu",
  "cpu",
  "motherboard",
  "ram",
  "psu",
  "case",
  "ssd",
  "cooler",
];

/** One game as the home/upgrade forms need it (from GET /api/meta). Curated
 *  tiered games carry the id of the demand tier their numbers come from. */
export type MetaGame = { id: string; nameFa: string; popularIr?: boolean; tier?: string };

/** One demand tier (from GET /api/meta gameTiers) — selectable as a workload. */
export type MetaTier = { id: string; nameFa: string; descFa: string };

/** One graphics-software profile (from GET /api/meta apps). */
export type MetaApp = { id: string; nameFa: string; examplesFa: string };

/** Score band for app scores: «پایه / مناسب / حرفه‌ای». */
export type AppLevel = { id: string; nameFa: string; max: number | null };

/** How an estimated game was placed in a tier (POST /api/intent approximations). */
export type Approximation = {
  title: string;
  gameId: string;
  tier: string;
  source: "curated" | "steam" | "llm";
};

/** GET /api/meta response (only the fields the frontend uses). */
export type MetaResponse = {
  games: MetaGame[];
  gameTiers: MetaTier[];
  apps?: MetaApp[];
  appLevels?: AppLevel[];
  cpus: { id: string; name: string; brand: string; legacy: boolean }[];
  gpuChips: { id: string; name: string; vendor: string; legacy: boolean }[];
};

export type GameData = {
  id: string;
  name: string;
  nameFa: string;
  keywords: string[];
  gpuRefFps: Record<Res, number>;
  cpuRefFps: Record<Res, number>;
  vramNeedGb: Record<Res, number>;
  verified: boolean;
};

export type GpuChipData = {
  id: string;
  family: string;
  vendor: string;
  name: string;
  vramGb: number;
  boardPowerW: number;
  perfIndex: number;
  defaultLengthMm: number;
  msrpUsd: number;
  legacy: boolean;
  verified: boolean;
};

export type CpuData = {
  id: string;
  brand: string;
  name: string;
  socket: string;
  memorySupport: string[];
  powerW: number;
  gamingIndex: number;
  boxIncludesCooler: boolean;
  msrpUsd: number;
  legacy: boolean;
  verified: boolean;
};

export type ChipRow = GpuChipData;
export type CpuRow = Omit<CpuData, "memorySupport"> & { memorySupport: string };

export type BestOffer = {
  id: string;
  shopId: string;
  shopName: string;
  shopCity: string;
  shopIsSample: boolean;
  priceToman: number;
  url: string;
  warranty: string | null;
  inStock: boolean;
  lastSeenAt: string;
};

export type CatalogProduct = {
  id: string;
  category: string;
  brand: string;
  name: string;
  isGeneric: boolean;
  needsReview: boolean;
  gpuChipId: string | null;
  gpuChip: ChipRow | null;
  modelLine: string | null;
  lengthMm: number | null;
  lengthEstimated: boolean;
  cpuModelId: string | null;
  cpuModel: CpuRow | null;
  packaging: string | null;
  socket: string | null;
  chipset: string | null;
  memoryType: string | null;
  formFactor: string | null;
  capacityGb: number | null;
  speedMhz: number | null;
  watt: number | null;
  rating: string | null;
  supportedFormFactors: string | null;
  maxGpuLengthMm: number | null;
  maxCoolerHeightMm: number | null;
  dimensionsEstimated: boolean;
  interface: string | null;
  coolerSockets: string | null;
  heightMm: number | null;
  maxPowerW: number | null;
  msrpUsd: number | null;
  best: BestOffer | null;
  offerCount: number;
  imageUrl: string | null;
};

export type DataStatus = {
  shops: number;
  offers: number;
  updatedAt: string | null;
  isSample: boolean;
};

export type ProductCardData = {
  id: string;
  category: string;
  brand: string;
  name: string;
  priceToman: number;
  offerCount: number;
  perfIndex: number | null;
  imageUrl: string | null;
  /** the shop's own listing title of the best offer (newer backends only) */
  offerTitle?: string | null;
  /** price change over the last 30 days in percent, 1 decimal (negative =
   *  cheaper now); null/absent = unknown or too little history */
  change30Pct?: number | null;
};

export type PartsResult = {
  items: ProductCardData[];
  total: number;
  page: number;
  pages: number;
};

export type FilterOptions = {
  brands: string[];
  chips: { id: string; name: string }[];
  vram: number[];
  sockets: string[];
  memoryTypes: string[];
  formFactors: string[];
  capacities: number[];
  watts: number[];
};

export type OfferRowData = {
  id: string;
  shopName: string;
  shopCity: string;
  title: string;
  desc: string | null;
  warranty: string | null;
  estimated: boolean;
  priceToman: number;
  inStock: boolean;
  url: string;
};

export type HistoryPoint = { date: string; minPrice: number };
export type SpecRow = { key: string; value: string };
export type GameFpsRow = { gameId: string; nameFa: string; fps: Record<Res, number> };

/** Cheapest in-stock price `fromToman` days ago vs now; pct negative = cheaper now. */
export type PriceChangeWindow = { fromToman: number; pct: number };
export type PriceChange = { d7: PriceChangeWindow | null; d30: PriceChangeWindow | null };

export type PartDetail = {
  /** absent on older backends */
  priceChange?: PriceChange | null;
  product: CatalogProduct;
  offers: OfferRowData[];
  history: HistoryPoint[];
  specs: SpecRow[];
  gameFps: GameFpsRow[] | null;
};

// Single source: build-query.ts derives Usage from its USAGES list.
export type { Usage };

/** What POST /api/intent understood (ok: true). */
export type IntentParsed = {
  usage?: Usage | null;
  budgetToman: number;
  games: string[];
  apps?: string[];
  resolution: Res;
  targetFps: number | null;
  ram32: boolean;
  ramGb?: number | null;
  mode: "build" | "upgrade";
};

/** What POST /api/intent understood when it could NOT find a budget/workload. */
export type IntentPartial = {
  usage?: Usage | null;
  games: string[];
  apps: string[];
  resolution: Res | null;
  targetFps: number | null;
  ram32: boolean;
  mode: "build" | "upgrade";
  approximations?: Approximation[];
};

/** POST /api/intent response. */
export type IntentResponse =
  | { ok: true; parsed: IntentParsed; approximations?: Approximation[] }
  | { ok: false; missing?: string[]; partial?: IntentPartial };

export type BuildRequest = {
  budgetToman: number;
  /** home form step 1; "daily" = no graphics card (games and apps empty) */
  usage?: Usage | null;
  games: string[];
  apps?: string[];
  resolution: Res;
  ram32: boolean;
  ramGb?: 16 | 32 | 64 | null;
  targetFps: number | null;
};

/** One hard/soft constraint check shown next to an app row (plan §8.4). */
export type AppCheck = {
  kind: "ram" | "vram" | "ssd" | "quicksync";
  need?: number | null;
  have?: number | null;
  ok: boolean;
};

export type PerAppRow = {
  appId: string;
  nameFa: string;
  score: number;
  level?: { id: string; nameFa: string } | null;
  limiter: string;
  checks: AppCheck[];
};

export type BuildPartRow = {
  category: string;
  productId: string;
  name: string;
  shopName: string;
  shopCity: string;
  priceToman: number;
  url: string;
  warranty: string | null;
  isEstimated: boolean;
  lengthEstimated: boolean;
  /** the shop's own listing title for the chosen offer (newer backends only) */
  offerTitle?: string | null;
};

/** "custom" = «سیستم شخصی‌سازی‌شده» (POST /api/build/custom, parts swapped by the user) */
export type RecCardId = "value" | "best" | "stretch" | "target" | "custom";

export type RecCard = {
  id: RecCardId;
  badges: RecCardId[];
  totalToman: number;
  score: number;
  fpsPerMillion: number;
  /** null in daily mode (no graphics card -> no bottleneck) */
  limiter: string | null;
  /** "index" when any app is selected (workload-score mode); absent for
   *  games-only requests (byte-parity with the old contract). */
  scoreKind?: "index" | "daily";
  perApp?: PerAppRow[];
  perGame: {
    gameId: string;
    nameFa: string;
    fps: number;
    low: number;
    high: number;
    limiter: string;
    vramShort: boolean;
    /** true when the numbers come from a demand tier, not the game's own
     *  benchmarks (tier-estimated, curated tiered or steam-<id> games) */
    approx?: boolean;
  }[];
  /** null in daily mode */
  gpuName: string | null;
  cpuName: string;
  parts: BuildPartRow[];
  compat: { ok: boolean; text: string }[];
  explanation: string;
  facts: Record<string, unknown>;
  extraToman: number | null;
  gainPct: number | null;
  /** what each part IS (not its price) — the four rows on the card */
  specs?: CardSpecs;
};

export type CardSpecs = {
  ram: { type: string | null; capacityGb: number | null };
  storage: { type: string | null; capacityGb: number | null };
  cpu: string;
  /** null = no graphics card (daily mode, built-in graphics) */
  gpu: string | null;
};

/** Results-page filter options allowed for this selection (server decides). */
export type BuildFilterOptions = {
  ram: number[];
  /** empty when the monitor does not change the result (work / daily) */
  res: Res[];
  /** 0 = «بدون هدف»; empty for work / daily */
  target: number[];
};

export type BuildResponse = {
  input: BuildRequest;
  dataStatus: DataStatus;
  cards: RecCard[];
  chart: {
    points: { totalToman: number; score: number }[];
    marks: { cardId: string; totalToman: number; score: number }[];
    budgetToman: number;
  };
  diminishingText: string | null;
  noResult: { cheapestTotal: number | null } | null;
  filters: BuildFilterOptions;
  /** signed token; send it to POST /api/explain to get AI explanations */
  explainToken: string;
};

// --- swap one part of a build (POST /api/build/alternatives, /api/build/custom)

/** Categories a part can be swapped in. The motherboard follows the CPU. */
export type SwapCategory = "gpu" | "cpu" | "ram" | "ssd" | "psu" | "case" | "cooler";

/** One product id per build category (`gpu` absent in daily mode, `cooler`
 *  absent when the CPU box has a cooler). */
export type BuildPartsMap = Partial<Record<Category, string>>;

/** A part changed automatically by a swap (a CPU of another platform brings
 *  its board, RAM of the board's type, a fitting cooler). toName null = removed. */
export type SwapChange = {
  category: Category;
  fromName: string | null;
  toName: string | null;
  productId: string | null;
};

export type SwapAlternative = {
  productId: string;
  name: string;
  offerTitle: string | null;
  priceToman: number;
  isEstimated: boolean;
  /** total of the whole build after the swap */
  totalToman: number;
  /** totalToman minus the current total (auto changes included) */
  priceDeltaToman: number;
  score: number;
  scoreDelta: number;
  fpsPerMillion: number;
  /** the complete part set after the swap (send it to /api/build/custom) */
  parts: BuildPartsMap;
  changes: SwapChange[];
  /** cpu / gpu only */
  perGame?: { gameId: string; nameFa: string; fps: number; fpsDelta: number }[];
  perApp?: { appId: string; nameFa: string; score: number; scoreDelta: number }[];
};

export type AlternativesResponse = {
  category: SwapCategory;
  scoreKind: "fps" | "index" | "daily";
  current: { productId: string; name: string; priceToman: number; totalToman: number; score: number };
  /** best value first (cpu/gpu: performance per million of the build; others: cheapest first) */
  items: SwapAlternative[];
  excludedCount: number;
  /** parts not listed, by reason: platform | psu | case | cooler | request */
  excluded: Record<string, number>;
};

/** Why POST /api/build/custom or /alternatives refused a part set (400 `reason`). */
export type InvalidReason = "unknown" | "unpriced" | "unusable" | "missing" | "below-limits" | "incompatible";

export type CustomBuildResponse = {
  input: BuildRequest;
  dataStatus: DataStatus;
  card: RecCard;
  explainToken: string;
};

export type UpgradeRequest = {
  cpuId: string;
  gpuChipId: string;
  ramType: "DDR4" | "DDR5";
  ramGb: 8 | 16 | 32;
  psuW: number | null;
  caseMaxGpuMm: number | null;
  budgetToman: number;
  games: string[];
  apps?: string[];
  resolution: Res;
};

/** App score before/after an upgrade (present only when apps were selected). */
export type UpgradePerAppRow = {
  appId: string;
  nameFa: string;
  oldScore: number | null;
  newScore: number;
  limiter: string;
};

export type UpgradeResultCard = {
  id: string;
  kind: "gpu" | "cpu" | "platform" | "both";
  title: string;
  costToman: number;
  gainPct: number;
  gainPerMillion: number;
  perGame: { gameId: string; nameFa: string; oldFps: number; newFps: number; limiter: string; vramShort: boolean; approx?: boolean }[];
  perApp?: UpgradePerAppRow[];
  parts: BuildPartRow[];
  warnings: string[];
  explanation: string;
  facts: Record<string, unknown>;
  maxGain: boolean;
};

export type UpgradeResponse = {
  input: UpgradeRequest;
  dataStatus: DataStatus;
  current: {
    perGame: {
      gameId: string;
      nameFa: string;
      fps: number;
      low: number;
      high: number;
      limiter: string;
      vramShort: boolean;
    }[];
    perApp?: { appId: string; nameFa: string; score: number }[];
    score: number;
    limiter: string;
  };
  results: UpgradeResultCard[];
  /** signed token; send it to POST /api/explain to get AI explanations */
  explainToken: string;
};

export const upgradeMaxGainLabel = "بیشترین افزایش فریم";
