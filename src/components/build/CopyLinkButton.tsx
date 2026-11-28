"use client";

import { useEffect, useRef, useState } from "react";
import { Link2 } from "lucide-react";
import Button from "@/components/ui/Button";
import { faBuild } from "@/lib/fa/build";

/** «کپی لینک این سیستم». Clipboard API first; if it is missing or refused
 *  (http, old browsers, permissions) falls back to a hidden textarea +
 *  execCommand, and as a last resort tells the user to copy the address bar.
 *  `href` = the path that reopens this exact system (defaults to the page URL).
 *  The result is announced in a live region that is always in the DOM. */
export default function CopyLinkButton({ href }: { href?: string | null }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  const show = (next: "copied" | "failed"): void => {
    setState(next);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), next === "copied" ? 2000 : 5000);
  };

  const legacyCopy = (text: string): boolean => {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch {
      return false;
    }
  };

  const copy = (): void => {
    const url = href ? new URL(href, window.location.origin).href : window.location.href;
    const clip = navigator.clipboard;
    if (!clip?.writeText) {
      show(legacyCopy(url) ? "copied" : "failed");
      return;
    }
    clip
      .writeText(url)
      .then(() => show("copied"))
      .catch(() => show(legacyCopy(url) ? "copied" : "failed"));
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="neutral" onClick={copy}>
        <span className="flex items-center gap-1.5">
          <Link2 size={16} aria-hidden="true" />
          {faBuild.copyLink}
        </span>
      </Button>
      <span
        role="status"
        className={`text-[13px] font-bold ${state === "failed" ? "text-danger-ink" : "text-ok-ink"}`}
      >
        {state === "copied" ? faBuild.copied : state === "failed" ? faBuild.copyFailed : ""}
      </span>
    </div>
  );
}
