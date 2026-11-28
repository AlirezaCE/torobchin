import { describe, expect, it } from "vitest";
import {
  DEFAULT_UPGRADE_STATE,
  parseUpgradeQuery,
  upgradeQuery,
  upgradeRequest,
  type UpgradeFormState,
} from "@/components/upgrade/upgrade-query";

const roundTrip = (s: UpgradeFormState) => parseUpgradeQuery(new URLSearchParams(upgradeQuery(s)));

describe("upgrade share URL", () => {
  it("round-trips games, apps and every field", () => {
    const s: UpgradeFormState = {
      cpu: "r5-5600",
      gpu: "rx-6600",
      ramType: "DDR5",
      ramGb: 32,
      psu: "650",
      caseGpu: "320",
      budgetM: 60,
      games: ["cs2", "warzone"],
      apps: ["video-edit"],
      res: "1440p",
    };
    const { state, complete } = roundTrip(s);
    expect(complete).toBe(true);
    expect(state).toEqual({ ...s, budgetM: state.budgetM });
    expect(upgradeQuery(s)).toContain("apps=video-edit");
  });

  it("an apps-only search stays apps-only (no default Warzone)", () => {
    const { state, complete } = roundTrip({ ...DEFAULT_UPGRADE_STATE, games: [], apps: ["design"] });
    expect(complete).toBe(true);
    expect(state.games).toEqual([]);
    expect(state.apps).toEqual(["design"]);
  });

  it("an incomplete or junk URL fills defaults and does not auto-search", () => {
    const { state, complete } = parseUpgradeQuery(new URLSearchParams("cpu=&psu=abc&caseGpu=<x>&games=NOT OK"));
    expect(complete).toBe(false);
    expect(state.cpu).toBe(DEFAULT_UPGRADE_STATE.cpu);
    expect(state.psu).toBe("");
    expect(state.caseGpu).toBe("");
    expect(state.games).toEqual(["warzone"]);
  });

  it("builds the POST body", () => {
    const body = upgradeRequest({ ...DEFAULT_UPGRADE_STATE, psu: "", caseGpu: "300", budgetM: 50 });
    expect(body.psuW).toBeNull();
    expect(body.caseMaxGpuMm).toBe(300);
    expect(body.budgetToman).toBe(50_000_000);
  });
});
