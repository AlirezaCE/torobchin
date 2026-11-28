"use client";

import { memo, useId } from "react";
import Card from "@/components/ui/Card";
import Chip from "@/components/ui/Chip";
import Select from "@/components/ui/Select";
import SectionTitle from "@/components/ui/SectionTitle";
import { faCommon } from "@/lib/fa/common";
import { faUpgrade } from "@/lib/fa/upgrade";
import { toFaDigits } from "@/lib/format";
import type { MetaResponse } from "@/lib/view-types";
import type { UpgradeFormState } from "./upgrade-query";

export type CurrentSystemFields = Pick<UpgradeFormState, "cpu" | "gpu" | "ramType" | "ramGb" | "psu" | "caseGpu">;

const PSU_OPTIONS = Array.from({ length: 15 }, (_, i) => 300 + i * 50); // 300..1000 step 50

const labelClass = "block text-sm text-ink mb-1";

type Options = { meta: MetaResponse | null };

// The full CPU / GPU lists: re-rendered only when `meta` changes, not on every
// form change (a slider tick, a chip click).
const CpuOptions = memo(function CpuOptions({ meta }: Options) {
  const intelCpus = meta?.cpus.filter((c) => c.brand === "intel") ?? [];
  const amdCpus = meta?.cpus.filter((c) => c.brand === "amd") ?? [];
  return (
    <>
      <optgroup label="Intel">
        {intelCpus.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </optgroup>
      <optgroup label="AMD">
        {amdCpus.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </optgroup>
    </>
  );
});

const GpuOptions = memo(function GpuOptions({ meta }: Options) {
  const nvidiaGpus = meta?.gpuChips.filter((c) => c.vendor === "nvidia") ?? [];
  const amdGpus = meta?.gpuChips.filter((c) => c.vendor === "amd") ?? [];
  return (
    <>
      <optgroup label="NVIDIA">
        {nvidiaGpus.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </optgroup>
      <optgroup label="AMD">
        {amdGpus.map((c) => (
          <option key={c.id} value={c.id}>{c.name}</option>
        ))}
      </optgroup>
    </>
  );
});

/** «سیستم فعلی من»: CPU, GPU, RAM, PSU and case clearance. Memoized on its own
 *  fields (primitives + a stable `update`), so the budget slider and the wants
 *  chips never re-render it. */
function UpgradeCurrentSystem({
  meta,
  update,
  ...fields
}: CurrentSystemFields & {
  meta: MetaResponse | null;
  update: (patch: Partial<UpgradeFormState>) => void;
}) {
  const id = useId();
  const caseGpuId = `${id}-case-gpu`;
  const caseGpuHintId = `${id}-case-gpu-hint`;

  return (
    <Card large>
      <SectionTitle>{faUpgrade.currentTitle}</SectionTitle>
      <div className="grid md:grid-cols-2 gap-4">
        {/* <Select> takes no id, so its label wraps it (implicit association) */}
        <label className="block">
          <span className={labelClass}>{faUpgrade.cpu}</span>
          <Select value={fields.cpu} onChange={(e) => update({ cpu: e.target.value })} ariaLabel={faUpgrade.cpu}>
            <CpuOptions meta={meta} />
          </Select>
        </label>
        <label className="block">
          <span className={labelClass}>{faUpgrade.gpu}</span>
          <Select value={fields.gpu} onChange={(e) => update({ gpu: e.target.value })} ariaLabel={faUpgrade.gpu}>
            <GpuOptions meta={meta} />
          </Select>
        </label>
        <fieldset>
          <legend className="text-sm text-ink mb-2">{faUpgrade.ram}</legend>
          <div className="flex flex-wrap gap-2 mb-2">
            {(["DDR4", "DDR5"] as const).map((t) => (
              <Chip key={t} selected={fields.ramType === t} onClick={() => update({ ramType: t })}>{t}</Chip>
            ))}
            {([8, 16, 32] as const).map((g) => (
              <Chip key={g} selected={fields.ramGb === g} onClick={() => update({ ramGb: g })}>
                {`${toFaDigits(g)} ${faCommon.gb}`}
              </Chip>
            ))}
          </div>
        </fieldset>
        <label className="block">
          <span className={labelClass}>{faUpgrade.psu}</span>
          <Select value={fields.psu} onChange={(e) => update({ psu: e.target.value })} ariaLabel={faUpgrade.psu}>
            <option value="">{faUpgrade.psuUnknown}</option>
            {PSU_OPTIONS.map((w) => (
              <option key={w} value={String(w)}>{`${toFaDigits(w)} ${faCommon.watt}`}</option>
            ))}
          </Select>
        </label>
        <div className="md:col-span-2">
          <label htmlFor={caseGpuId} className={labelClass}>{faUpgrade.caseGpu}</label>
          <div className="flex items-center gap-2">
            <input
              id={caseGpuId}
              type="number"
              inputMode="numeric"
              min={150}
              max={500}
              placeholder={faUpgrade.caseGpuPlaceholder}
              aria-label={faUpgrade.caseGpu}
              aria-describedby={caseGpuHintId}
              className="h-10 w-full md:w-64 rounded-lg border border-line bg-surface px-3 text-sm text-ink placeholder:text-muted"
              value={fields.caseGpu}
              onChange={(e) => update({ caseGpu: e.target.value })}
            />
            <span id={caseGpuHintId} className="text-[13px] text-muted">{faCommon.mm}</span>
          </div>
        </div>
      </div>
    </Card>
  );
}

export default memo(UpgradeCurrentSystem);
