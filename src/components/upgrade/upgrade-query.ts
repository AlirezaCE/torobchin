// Upgrade form state <-> /upgrade?... share URL. Pure (unit-tested): the URL
// written after a search must read back into the same form state.
import { isWorkloadId } from "@/lib/build-query";
import { UPGRADE_BUDGET_DEFAULT_M, UPGRADE_BUDGET_MAX_M, UPGRADE_BUDGET_MIN_M, clampBudgetM } from "@/lib/budget";
import type { Res, UpgradeRequest } from "@/lib/view-types";

export type UpgradeFormState = {
  cpu: string;
  gpu: string;
  ramType: "DDR4" | "DDR5";
  ramGb: 8 | 16 | 32;
  psu: string; // "" = نمی‌دانم
  caseGpu: string; // "" = نمی‌دانم
  budgetM: number;
  games: string[];
  apps: string[];
  res: Res;
};

export const DEFAULT_UPGRADE_STATE: UpgradeFormState = {
  cpu: "i5-12400f",
  gpu: "rtx-4060",
  ramType: "DDR4",
  ramGb: 16,
  psu: "",
  caseGpu: "",
  budgetM: UPGRADE_BUDGET_DEFAULT_M,
  games: ["warzone"],
  apps: [],
  res: "1080p",
};

/** Query string (without "?") for the share URL. */
export function upgradeQuery(state: UpgradeFormState): string {
  const q = new URLSearchParams();
  q.set("cpu", state.cpu);
  q.set("gpu", state.gpu);
  q.set("ramType", state.ramType);
  q.set("ramGb", String(state.ramGb));
  q.set("psu", state.psu);
  q.set("caseGpu", state.caseGpu);
  q.set("budget", String(state.budgetM));
  q.set("games", state.games.join(","));
  if (state.apps.length > 0) q.set("apps", state.apps.join(","));
  q.set("res", state.res);
  return q.toString();
}

type Getter = { get: (key: string) => string | null; has: (key: string) => boolean };

/** Form state from the URL, plus whether the URL is complete enough to search right away. */
export function parseUpgradeQuery(sp: Getter): { state: UpgradeFormState; complete: boolean } {
  const games = (sp.get("games") ?? "").split(",").filter(isWorkloadId);
  const apps = (sp.get("apps") ?? "").split(",").filter(isWorkloadId).slice(0, 3);
  const ramGb = sp.get("ramGb") ?? "";
  const budget = Number(sp.get("budget"));
  const caseGpu = sp.get("caseGpu") ?? "";
  const psu = sp.get("psu") ?? "";
  const state: UpgradeFormState = {
    cpu: sp.get("cpu") || DEFAULT_UPGRADE_STATE.cpu,
    gpu: sp.get("gpu") || DEFAULT_UPGRADE_STATE.gpu,
    ramType: sp.get("ramType") === "DDR5" ? "DDR5" : "DDR4",
    ramGb: (["8", "16", "32"].includes(ramGb) ? Number(ramGb) : 16) as 8 | 16 | 32,
    psu: /^\d{2,4}$/.test(psu) ? psu : "",
    caseGpu: /^\d{2,3}$/.test(caseGpu) ? caseGpu : "",
    budgetM: sp.has("budget") && sp.get("budget") !== "" && Number.isFinite(budget)
      ? clampBudgetM(budget, UPGRADE_BUDGET_MIN_M, UPGRADE_BUDGET_MAX_M)
      : DEFAULT_UPGRADE_STATE.budgetM,
    games: games.length >= 1 ? games.slice(0, 3) : apps.length > 0 ? [] : ["warzone"],
    apps,
    res: sp.get("res") === "1440p" ? "1440p" : "1080p",
  };
  const required = ["cpu", "gpu", "ramType", "ramGb", "budget", "res"];
  const hasWorkload = sp.get("games") !== null || sp.get("apps") !== null;
  const complete = required.every((k) => sp.get(k) !== null && sp.get(k) !== "") && hasWorkload;
  return { state, complete };
}

/** POST /api/upgrade body for a form state. */
export function upgradeRequest(state: UpgradeFormState): UpgradeRequest {
  return {
    cpuId: state.cpu,
    gpuChipId: state.gpu,
    ramType: state.ramType,
    ramGb: state.ramGb,
    psuW: state.psu ? Number(state.psu) : null,
    caseMaxGpuMm: state.caseGpu ? Number(state.caseGpu) : null,
    budgetToman: state.budgetM * 1_000_000,
    games: state.games,
    apps: state.apps,
    resolution: state.res,
  };
}
