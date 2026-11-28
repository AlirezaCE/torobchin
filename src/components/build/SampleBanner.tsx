import { AlertTriangle } from "lucide-react";
import { fa } from "@/lib/fa";

export default function SampleBanner() {
  return (
    <div className="flex items-start gap-2 bg-warn-bg text-warn-ink rounded-lg p-3 text-sm leading-6 my-3">
      <AlertTriangle size={16} className="shrink-0 mt-1" />
      <span>{fa.build.sampleBanner}</span>
    </div>
  );
}
