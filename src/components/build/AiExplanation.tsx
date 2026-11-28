"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Sparkles } from "lucide-react";
import Spinner from "@/components/ui/Spinner";
import { faBuild } from "@/lib/fa/build";

/** The AI paragraph of a card, as a quiet block: a 2px inline-start rule in the
 *  AI colour, a small icon + title and 13px body text clamped to two lines with
 *  a «بیشتر / کمتر» toggle (only when the text really is longer). */
export default function AiExplanation({
  text,
  method = "template",
  loading = false,
}: {
  text: string;
  method?: "llm" | "template";
  loading?: boolean;
}) {
  const bodyId = useId();
  const bodyRef = useRef<HTMLParagraphElement>(null);
  const [expanded, setExpanded] = useState(false);
  // before measuring (server render) guess from the length, then use the real layout
  const [overflows, setOverflows] = useState(text.length > 90);

  useEffect(() => {
    const el = bodyRef.current;
    if (!el || expanded) return;
    const measure = (): void => setOverflows(el.scrollHeight > el.clientHeight + 1);
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [text, expanded]);

  return (
    <div className="border-s-2 border-ai ps-3">
      <div className="flex items-center gap-1.5 mb-0.5">
        <Sparkles size={14} className="text-ai shrink-0" aria-hidden="true" />
        <span className="text-[13px] font-bold text-ai-ink">{faBuild.whyTitle}</span>
        {loading && <Spinner size={14} />}
      </div>
      <p
        id={bodyId}
        ref={bodyRef}
        className={`text-[13px] leading-5 text-ink ${expanded ? "" : "line-clamp-2"}`}
      >
        {text}
      </p>
      {expanded && method === "llm" && <p className="text-[13px] leading-5 text-muted mt-1">{faBuild.aiNote}</p>}
      {(overflows || expanded) && (
        <button
          type="button"
          className="inline-flex items-center pointer-coarse:min-h-11 text-[13px] font-bold text-brand hover:underline"
          aria-expanded={expanded}
          aria-controls={bodyId}
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? faBuild.aiLess : faBuild.aiMore}
        </button>
      )}
    </div>
  );
}
