"use client";

import { useState, type KeyboardEvent } from "react";
import { ArrowUp } from "lucide-react";
import { faHome } from "@/lib/fa/home";

export default function AiSearchBar({
  onSubmit,
  busy = false,
}: {
  onSubmit: (text: string) => void;
  busy?: boolean;
}) {
  const [text, setText] = useState("");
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
        className="w-full resize-none bg-transparent rounded-3xl py-3 ps-12 pointer-coarse:ps-14 pe-5 text-base font-bold text-ink outline-none peer"
        // the visible hint is the two spans below (CSS picks one by width): a
        // JS matchMedia swap flipped the text after hydration
        placeholder=" "
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        aria-label={faHome.aiPlaceholder}
        maxLength={500}
      />
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 hidden peer-placeholder-shown:block ps-12 pointer-coarse:ps-14 pe-5 py-3 text-base text-muted truncate"
      >
        <span className="max-[519px]:hidden">{faHome.aiPlaceholder}</span>
        <span className="min-[520px]:hidden">{faHome.aiPlaceholderShort}</span>
      </span>
      <button
        type="button"
        onClick={submit}
        disabled={busy}
        aria-label={faHome.aiSubmit}
        className="absolute start-2 bottom-2 pointer-coarse:bottom-0.5 pointer-coarse:start-0.5 inline-flex items-center justify-center w-8 h-8 pointer-coarse:w-11 pointer-coarse:h-11 rounded-full text-on-ai bg-[linear-gradient(90deg,var(--color-ai),var(--color-ai-2))] disabled:bg-none disabled:bg-subtle disabled:text-muted disabled:cursor-not-allowed"
      >
        <ArrowUp size={16} aria-hidden="true" />
      </button>
    </div>
  );
}
