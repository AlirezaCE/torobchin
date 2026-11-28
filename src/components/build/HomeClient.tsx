"use client";

import { useState } from "react";
import Card from "@/components/ui/Card";
import Spinner from "@/components/ui/Spinner";
import { isAbortError, useLatestRequest } from "@/lib/use-latest-request";
import PresetChips from "./PresetChips";
import LastSearchChip from "./LastSearchChip";
import BuildForm from "./BuildForm";
import AiSearchBar from "./AiSearchBar";
import IntentConfirm, { type IntentParsed } from "./IntentConfirm";
import { usageOf, valuesFromRequest, type FormValues, type Usage } from "@/lib/build-query";
import { faCommon } from "@/lib/fa/common";
import { faHome } from "@/lib/fa/home";
import type { Approximation, MetaApp, MetaGame, MetaTier, Res } from "@/lib/view-types";

/** What POST /api/intent understood when it could NOT find a budget. */
type IntentPartial = {
  usage?: Usage | null;
  games: string[];
  apps: string[];
  resolution: Res | null;
  targetFps: number | null;
  ram32: boolean;
  mode: "build" | "upgrade";
  approximations?: Approximation[];
};

type IntentResponse =
  | { ok: true; parsed: IntentParsed; approximations?: Approximation[] }
  | { ok: false; missing?: string[]; partial?: IntentPartial };

type IntentState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "done"; parsed: IntentParsed; approximations: Approximation[] }
  | { status: "needBudget" } // understood games/resolution, form pre-filled, only budget missing
  | { status: "needWorkload" } // no game/software understood — the user must pick one
  | { status: "needWorkloadAndBudget" }
  | { status: "failed" }
  | { status: "rateLimited" };

/** "smooth" unless the user asked the OS to reduce motion. */
function scrollBehavior(): ScrollBehavior {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

// The interactive part of the home page: AI search box, preset chips and the build form.
export default function HomeClient({
  games,
  tiers,
  apps,
  initialValues,
}: {
  games: MetaGame[] | null;
  tiers: MetaTier[] | null;
  apps: MetaApp[] | null;
  initialValues: FormValues;
}) {
  const [values, setValues] = useState<FormValues>(initialValues);
  const [intent, setIntent] = useState<IntentState>({ status: "idle" });
  const latest = useLatestRequest(); // an older reply can never overwrite a newer one
  const gameNames: Record<string, string> = Object.fromEntries((games ?? []).map((g) => [g.id, g.nameFa]));
  const tierNames: Record<string, string> = Object.fromEntries((tiers ?? []).map((t) => [t.id, t.nameFa]));

  const prefillFromPartial = (partial: IntentPartial): void => {
    setValues((v) => {
      const games = partial.games.length > 0 ? partial.games : v.games;
      const apps = partial.apps?.length > 0 ? partial.apps : v.apps;
      // pre-fill step 1 from what was understood (daily / gaming / work)
      const usage = usageOf({ usage: partial.usage ?? null, games: partial.games, apps: partial.apps ?? [] }) ?? v.usage;
      return {
      ...v,
      usage,
      games,
      apps,
      res: partial.resolution ?? v.res,
      target: partial.targetFps ?? v.target,
      ram: partial.ram32 ? 32 : v.ram,
      };
    });
  };

  const askForBudget = (partial: IntentPartial): void => {
    prefillFromPartial(partial);
    setIntent({ status: "needBudget" });
    document.getElementById("build-form")?.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
    document.getElementById("budget-slider")?.focus({ preventScroll: true });
  };

  const askForWorkload = (partial: IntentPartial | undefined, budgetMissing: boolean): void => {
    if (partial) prefillFromPartial(partial);
    setIntent({ status: budgetMissing ? "needWorkloadAndBudget" : "needWorkload" });
    document.getElementById("build-form")?.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
  };

  const handleIntent = (text: string): void => {
    const ticket = latest.start(); // aborts the previous request, if any
    setIntent({ status: "loading" });
    fetch("/api/intent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
      signal: ticket.signal,
    })
      .then(async (r) => {
        if (!ticket.isLatest()) return;
        if (r.status === 429) {
          setIntent({ status: "rateLimited" });
          return;
        }
        if (!r.ok) throw new Error("intent");
        const data = (await r.json()) as IntentResponse;
        if (!ticket.isLatest()) return;
        if (data.ok) {
          setIntent({ status: "done", parsed: data.parsed, approximations: data.approximations ?? [] });
          return;
        }
        const missing = data.missing ?? [];
        // G4: no silent warzone — when no workload was understood, ask for one
        if (missing.includes("workload")) {
          askForWorkload(data.partial, missing.includes("budget"));
          return;
        }
        const partial = data.partial;
        if (
          partial &&
          (partial.usage === "daily" || partial.games.length > 0 || (partial.apps?.length ?? 0) > 0 || partial.resolution !== null)
        ) {
          askForBudget(partial);
          return;
        }
        setIntent({ status: "failed" });
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || !ticket.isLatest()) return;
        setIntent({ status: "failed" });
      });
  };

  const editFromIntent = (p: IntentParsed): void => {
    setValues(valuesFromRequest(p));
    document.getElementById("build-form")?.scrollIntoView({ behavior: scrollBehavior() });
  };

  return (
    <>
      <div className="max-w-[680px] mx-auto mt-6">
        <AiSearchBar onSubmit={handleIntent} busy={intent.status === "loading"} />
        {/* progress, the confirmation and the "pick it in the form" hints are
            announced politely (the region exists before its content does) */}
        <div role="status">
          {intent.status === "loading" && (
            <div className="flex justify-center mt-4">
              <Spinner bare />
              <span className="sr-only">{faCommon.loading}</span>
            </div>
          )}
          {intent.status === "done" && (
            <IntentConfirm
              parsed={intent.parsed}
              approximations={intent.approximations}
              gameNames={gameNames}
              tierNames={tierNames}
              appNames={Object.fromEntries((apps ?? []).map((a) => [a.id, a.nameFa]))}
              onEdit={editFromIntent}
            />
          )}
          {intent.status === "needBudget" && (
            <p className="text-sm text-action-ink mt-4 leading-6">{faHome.intentNeedBudget}</p>
          )}
          {intent.status === "needWorkload" && (
            <p className="text-sm text-action-ink mt-4 leading-6">{faHome.intentNeedWorkload}</p>
          )}
          {intent.status === "needWorkloadAndBudget" && (
            <p className="text-sm text-action-ink mt-4 leading-6">{faHome.intentNeedWorkloadAndBudget}</p>
          )}
        </div>
        {/* failures interrupt: role="alert" */}
        {intent.status === "failed" && (
          <p role="alert" className="text-sm text-danger-ink mt-4 leading-6">{faHome.intentFailed}</p>
        )}
        {intent.status === "rateLimited" && (
          <p role="alert" className="text-sm text-danger-ink mt-4 leading-6">{faHome.tooManyRequests}</p>
        )}
      </div>

      {/* the two fast paths (type it / pick a ready-made build) sit together
          above the divider; the manual form is below it */}
      <div className="max-w-[680px] mx-auto mt-4">
        <LastSearchChip
          names={{ ...gameNames, ...tierNames, ...Object.fromEntries((apps ?? []).map((a) => [a.id, a.nameFa])) }}
          onRestore={(v) => {
            setValues(v);
            document.getElementById("build-form")?.scrollIntoView({ behavior: scrollBehavior(), block: "center" });
          }}
        />
        <PresetChips onSelect={setValues} />
      </div>

      <div className="flex items-center gap-3 max-w-[680px] mx-auto my-6">
        <span className="flex-1 h-px bg-line" aria-hidden="true" />
        <span className="text-[13px] text-muted">{faHome.or}</span>
        <span className="flex-1 h-px bg-line" aria-hidden="true" />
      </div>

      <Card large className="max-w-[680px] mx-auto">
        <div id="build-form">
          <BuildForm games={games} tiers={tiers} apps={apps} values={values} setValues={setValues} />
        </div>
      </Card>
    </>
  );
}
