"use client";

import { useId } from "react";
import Card from "@/components/ui/Card";
import Chip from "@/components/ui/Chip";
import Select from "@/components/ui/Select";
import SectionTitle from "@/components/ui/SectionTitle";
import { fa } from "@/lib/fa";
import { toFaDigits } from "@/lib/format";
import type { MetaResponse } from "@/lib/view-types";
import type { UpgradeFormState } from "./upgrade-query";

const PSU_OPTIONS = Array.from({ length: 15 }, (_, i) => 300 + i * 50); // 300..1000 step 50

const labelClass = "block text-sm text-ink mb-1";

/** «سیستم فعلی من»: CPU, GPU, RAM, PSU and case clearance. */
export default function UpgradeCurrentSystem({
  meta,
  form,
  update,
}: {
  meta: MetaResponse | null;
  form: UpgradeFormState;
  update: (patch: Partial<UpgradeFormState>) => void;
}) {
  const id = useId();
  const caseGpuId = `${id}-case-gpu`;
  const caseGpuHintId = `${id}-case-gpu-hint`;
  const intelCpus = meta?.cpus.filter((c) => c.brand === "intel") ?? [];
  const amdCpus = meta?.cpus.filter((c) => c.brand === "amd") ?? [];
  const nvidiaGpus = meta?.gpuChips.filter((c) => c.vendor === "nvidia") ?? [];
  const amdGpus = meta?.gpuChips.filter((c) => c.vendor === "amd") ?? [];

  return (
    <Card large>
      <SectionTitle>{fa.upgrade.currentTitle}</SectionTitle>
      <div className="grid md:grid-cols-2 gap-4">
        {/* <Select> takes no id, so its label wraps it (implicit association) */}
        <label className="block">
          <span className={labelClass}>{fa.upgrade.cpu}</span>
          <Select value={form.cpu} onChange={(e) => update({ cpu: e.target.value })} ariaLabel={fa.upgrade.cpu}>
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
          </Select>
        </label>
        <label className="block">
          <span className={labelClass}>{fa.upgrade.gpu}</span>
          <Select value={form.gpu} onChange={(e) => update({ gpu: e.target.value })} ariaLabel={fa.upgrade.gpu}>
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
          </Select>
        </label>
        <fieldset>
          <legend className="text-sm text-ink mb-2">{fa.upgrade.ram}</legend>
          <div className="flex flex-wrap gap-2 mb-2">
            {(["DDR4", "DDR5"] as const).map((t) => (
              <Chip key={t} selected={form.ramType === t} onClick={() => update({ ramType: t })}>{t}</Chip>
            ))}
            {([8, 16, 32] as const).map((g) => (
              <Chip key={g} selected={form.ramGb === g} onClick={() => update({ ramGb: g })}>
                {`${toFaDigits(g)} ${fa.common.gb}`}
              </Chip>
            ))}
          </div>
        </fieldset>
        <label className="block">
          <span className={labelClass}>{fa.upgrade.psu}</span>
          <Select value={form.psu} onChange={(e) => update({ psu: e.target.value })} ariaLabel={fa.upgrade.psu}>
            <option value="">{fa.upgrade.psuUnknown}</option>
            {PSU_OPTIONS.map((w) => (
              <option key={w} value={String(w)}>{`${toFaDigits(w)} ${fa.common.watt}`}</option>
            ))}
          </Select>
        </label>
        <div className="md:col-span-2">
          <label htmlFor={caseGpuId} className={labelClass}>{fa.upgrade.caseGpu}</label>
          <div className="flex items-center gap-2">
            <input
              id={caseGpuId}
              type="number"
              inputMode="numeric"
              min={150}
              max={500}
              placeholder={fa.upgrade.caseGpuPlaceholder}
              aria-label={fa.upgrade.caseGpu}
              aria-describedby={caseGpuHintId}
              className="h-10 w-full md:w-64 rounded-lg border border-line bg-surface px-3 text-sm text-ink placeholder:text-muted"
              value={form.caseGpu}
              onChange={(e) => update({ caseGpu: e.target.value })}
            />
            <span id={caseGpuHintId} className="text-[13px] text-muted">{fa.common.mm}</span>
          </div>
        </div>
      </div>
    </Card>
  );
}
