import { Sparkles } from "lucide-react";
import Spinner from "@/components/ui/Spinner";
import { fa } from "@/lib/fa";

export default function AiExplanation({
  text,
  method = "template",
  loading = false,
}: {
  text: string;
  method?: "llm" | "template";
  loading?: boolean;
}) {
  return (
    <div className="bg-ai-bg border border-ai-border border-s-4 border-s-ai rounded-lg p-3">
      <div className="flex items-center gap-2 mb-1">
        <Sparkles size={16} className="text-ai" />
        <span className="text-sm font-bold text-ai-ink">{fa.build.whyTitle}</span>
        {loading && <Spinner />}
      </div>
      <p className="text-sm text-ink leading-6">{text}</p>
      {method === "llm" && <p className="text-xs text-muted mt-1">{fa.build.aiNote}</p>}
    </div>
  );
}
