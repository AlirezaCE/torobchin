import { AlertTriangle } from "lucide-react";
import { faBuild } from "@/lib/fa/build";

export default function SampleBanner() {
  return (
    <div className="flex items-start gap-2 bg-warn-bg text-warn-ink rounded-lg p-3 text-sm leading-6 my-3">
      <AlertTriangle size={16} className="shrink-0 mt-1" />
      <span>{faBuild.sampleBanner}</span>
    </div>
  );
}
