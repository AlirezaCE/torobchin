"use client";

import { useEffect, useState, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";
import { fa } from "@/lib/fa";

export default function AiSearchBar({
  onSubmit,
  busy = false,
}: {
  onSubmit: (text: string) => void;
  busy?: boolean;
}) {
  const [text, setText] = useState("");
  // the long example clips on phones — use the short one below 520px
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 519px)");
    const update = (): void => setNarrow(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const submit = (): void => {
    const t = text.trim();
    if (t && !busy) onSubmit(t); // Enter while a request is in flight does nothing
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>): void => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  return (
    <div className="relative flex items-center bg-surface rounded-3xl border border-line min-h-12 focus-within:border-ai">
      <textarea
        rows={1}
        className="w-full resize-none bg-transparent rounded-3xl py-3 ps-12 pointer-coarse:ps-14 pe-5 text-base font-bold text-ink placeholder:text-muted placeholder:font-normal outline-none"
        placeholder={narrow ? fa.home.aiPlaceholderShort : fa.home.aiPlaceholder}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        aria-label={fa.home.aiPlaceholder}
        maxLength={500}
      />
      <button
        type="button"
        onClick={submit}
        disabled={busy}
        aria-label={fa.home.aiSubmit}
        className="absolute start-2 bottom-2 pointer-coarse:bottom-0.5 pointer-coarse:start-0.5 inline-flex items-center justify-center w-8 h-8 pointer-coarse:w-11 pointer-coarse:h-11 rounded-full text-on-ai bg-[linear-gradient(90deg,var(--color-ai),var(--color-ai-2))] disabled:bg-none disabled:bg-subtle disabled:text-muted disabled:cursor-not-allowed"
      >
        <ArrowUp size={16} aria-hidden="true" />
      </button>
    </div>
  );
}
